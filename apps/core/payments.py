"""Provider-neutral payment state transitions.

Provider adapters must authenticate the notification and verify the transaction
with the provider API before calling ``confirm_verified_payment``.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
import uuid

from django.conf import settings
from django.core.mail import send_mail
from django.db import models, transaction
from django.utils import timezone
from datetime import timedelta

from .models import CommissionRule, CreatorEarning, Enrollment, EventReservation, Order, PaymentTransaction, SellerApplication, SellerPayoutRequest


class PaymentVerificationError(ValueError):
    pass


class NotchPayError(Exception):
    pass


class NotchPayUnavailable(NotchPayError):
    """The request outcome is uncertain; keep its transaction open for webhook reconciliation."""


class NotchPayRejected(NotchPayError):
    """Notch Pay explicitly rejected the request."""


def resolve_creator_commission_rule(creator, offer_type, at):
    rules = CommissionRule.objects.filter(is_active=True, starts_at__lte=at).filter(
        models.Q(ends_at__isnull=True) | models.Q(ends_at__gt=at),
    ).filter(
        models.Q(creator=creator) | models.Q(creator__isnull=True),
    ).filter(offer_type__in=(CommissionRule.OfferType.ALL, offer_type))
    return max(rules, key=lambda rule: (rule.creator_id == creator.pk, rule.offer_type == offer_type, rule.starts_at), default=None)


def _record_creator_earning(*, payment, creator, title, gross_amount, offer_type, source):
    now = timezone.now()
    rule = resolve_creator_commission_rule(creator, offer_type, now)
    approved = SellerApplication.objects.filter(email__iexact=creator.email, status=SellerApplication.Status.ACCEPTED).exists()
    if not rule:
        status, available_at, rate, commission, net = CreatorEarning.Status.POLICY_PENDING, None, None, None, None
    else:
        rate = rule.commission_bps
        commission = gross_amount * rate // 10000
        net = gross_amount - commission
        available_at = now + timedelta(days=rule.settlement_days)
        status = CreatorEarning.Status.SELLER_REVIEW if not approved else (
            CreatorEarning.Status.CLEARING if available_at > now else CreatorEarning.Status.AVAILABLE
        )
    defaults = {
        "creator": creator, "payment_transaction": payment, "offer_type": offer_type, "offer_title": title,
        "gross_amount_xaf": gross_amount, "commission_rule": rule,
        "commission_bps": rate, "commission_amount_xaf": commission, "net_amount_xaf": net,
        "status": status, "hold_reason": "" if approved else "La validation du vendeur doit être vérifiée.",
        "available_at": available_at,
    }
    CreatorEarning.objects.get_or_create(**source, defaults=defaults)


def record_creator_earnings(payment):
    """Create immutable commission snapshots after a verified sale."""
    if payment.order_id:
        order = payment.order
        items = list(order.items.select_related("product__creator", "course__instructor"))
        subtotal = sum(item.line_total_fcfa for item in items)
        allocated = 0
        for index, item in enumerate(items):
            # Attribute discounts proportionally so creator revenue never exceeds the amount collected.
            gross_amount = (order.total_fcfa - allocated) if index == len(items) - 1 else (
                order.total_fcfa * item.line_total_fcfa // subtotal if subtotal else 0
            )
            allocated += gross_amount
            creator = item.product.creator if item.product_id else item.course.instructor
            if not creator:
                continue
            offer_type = CommissionRule.OfferType.PRODUCT if item.product_id else CommissionRule.OfferType.COURSE
            _record_creator_earning(
                payment=payment, creator=creator, title=item.product_title,
                gross_amount=gross_amount, offer_type=offer_type,
                source={"order_item": item, "event_reservation": None},
            )
    elif payment.event_reservation_id:
        reservation = payment.event_reservation
        creator = reservation.event.creator
        if creator:
            _record_creator_earning(
                payment=payment, creator=creator, title=reservation.event.title,
                gross_amount=reservation.event.ticket_price, offer_type=CommissionRule.OfferType.EVENT,
                source={"order_item": None, "event_reservation": reservation},
            )


def notchpay_request(path, *, method="GET", payload=None, transfer_auth=False):
    api_key = getattr(settings, "NOTCHPAY_PUBLIC_KEY", "")
    if not api_key:
        raise NotchPayRejected("La clé publique Notch Pay n'est pas configurée.")
    base_url = getattr(settings, "NOTCHPAY_API_BASE_URL", "https://api.notchpay.co").rstrip("/")
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Authorization": api_key, "Accept": "application/json", "Content-Type": "application/json"}
    if transfer_auth:
        grant_key = getattr(settings, "NOTCHPAY_PRIVATE_KEY", "")
        if not grant_key:
            raise NotchPayRejected("La cle privee Notch Pay (X-Grant) n'est pas configuree.")
        headers["X-Grant"] = grant_key
    request = urllib.request.Request(f"{base_url}{path}", data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        exc.read(2048)
        if exc.code >= 500:
            raise NotchPayUnavailable("Notch Pay n'a pas encore confirmé le résultat de la demande.") from exc
        raise NotchPayRejected(f"Notch Pay a refusé la requête ({exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise NotchPayUnavailable("Notch Pay ne répond pas encore. La demande reste en vérification.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NotchPayUnavailable("La réponse de Notch Pay est illisible; la transaction reste en vérification.") from exc
    if not isinstance(result, dict):
        raise NotchPayUnavailable("La réponse de Notch Pay est invalide.")
    return result


def _notchpay_transaction(response):
    data = response.get("data", response)
    if isinstance(data, dict):
        if isinstance(data.get("transaction"), dict):
            return data["transaction"]
        if isinstance(response.get("transaction"), dict):
            return response["transaction"]
        return data
    return {}


def _notchpay_transfer(response):
    if not isinstance(response, dict):
        return {}
    data = response.get("data", response)
    if isinstance(data, dict):
        transfer = data.get("transfer") or response.get("transfer")
        return transfer if isinstance(transfer, dict) else data
    return {}


def _release_payout_earnings(payout):
    payout.earnings.filter(status=CreatorEarning.Status.PAYOUT_PENDING).update(
        status=CreatorEarning.Status.AVAILABLE, payout_request=None, paid_at=None,
    )


@transaction.atomic
def _save_notchpay_transfer_state(payout_id, transfer, raw_response=None):
    payout = SellerPayoutRequest.objects.select_for_update().get(pk=payout_id)
    reference = str(transfer.get("reference") or "")
    transfer_id = str(transfer.get("id") or "")
    if reference and reference != payout.transfer_reference:
        raise PaymentVerificationError("La reference du transfert Notch Pay ne correspond pas.")
    amount = transfer.get("amount")
    if amount is not None and int(amount) != payout.amount_xaf:
        raise PaymentVerificationError("Le montant du transfert Notch Pay ne correspond pas.")
    currency = transfer.get("currency")
    if currency and currency != "XAF":
        raise PaymentVerificationError("La devise du transfert Notch Pay n'est pas XAF.")
    status = str(transfer.get("status") or "").lower()
    if status not in {"pending", "processing", "complete", "failed", "canceled", "cancelled"}:
        raise NotchPayUnavailable("Notch Pay a renvoye un statut de transfert inconnu.")
    if payout.status == SellerPayoutRequest.Status.PAID:
        return payout
    if payout.status in (SellerPayoutRequest.Status.FAILED, SellerPayoutRequest.Status.REJECTED):
        return payout
    payout.provider_transfer_id = transfer_id or payout.provider_transfer_id
    payout.provider_response = raw_response or transfer
    payout.failure_reason = str(transfer.get("failure_reason") or "")[:240]
    if status == "complete":
        payout.status = SellerPayoutRequest.Status.PAID
        payout.paid_at = timezone.now()
        payout.earnings.filter(status=CreatorEarning.Status.PAYOUT_PENDING).update(
            status=CreatorEarning.Status.PAID, paid_at=payout.paid_at,
        )
    elif status in ("failed", "canceled", "cancelled"):
        payout.status = SellerPayoutRequest.Status.FAILED
        if not payout.failure_reason:
            payout.failure_reason = "Le transfert Notch Pay a echoue ou ete annule."
        _release_payout_earnings(payout)
    else:
        payout.status = SellerPayoutRequest.Status.PROCESSING
    payout.save(update_fields=("status", "provider_transfer_id", "provider_response", "failure_reason", "paid_at", "updated_at"))
    return payout


def initiate_notchpay_transfer(payout_id):
    """Submit one approved payout using a durable idempotency reference."""
    if not getattr(settings, "NOTCHPAY_PUBLIC_KEY", "") or not getattr(settings, "NOTCHPAY_PRIVATE_KEY", ""):
        raise NotchPayRejected("Configurez NOTCHPAY_PUBLIC_KEY et NOTCHPAY_PRIVATE_KEY avant d'envoyer les reversements.")
    with transaction.atomic():
        payout = SellerPayoutRequest.objects.select_for_update().select_related("creator").get(pk=payout_id)
        if payout.status != SellerPayoutRequest.Status.APPROVED:
            raise NotchPayRejected("Seule une demande approuvee peut etre envoyee.")
        if payout.transfer_reference or payout.provider_transfer_id:
            raise NotchPayRejected("Cette demande possede deja une reference de transfert. Actualisez son statut; ne la renvoyez pas.")
        payout.transfer_reference = "zg_" + uuid.uuid4().hex
        payout.status = SellerPayoutRequest.Status.PROCESSING
        payout.failure_reason = ""
        payout.save(update_fields=("transfer_reference", "status", "failure_reason", "updated_at"))
        reference = payout.transfer_reference
        payload = {
            "amount": payout.amount_xaf,
            "currency": "XAF",
            "beneficiary_data": {
                "name": payout.recipient_name,
                "phone": payout.phone_number,
                "email": payout.creator.email,
                "country": "CM",
            },
            "channel": payout.channel,
            "description": f"Reversement ZENOBEGLOBE {payout.pk}",
            "reference": reference,
        }
    try:
        response = notchpay_request("/transfers", method="POST", payload=payload, transfer_auth=True)
    except NotchPayUnavailable as exc:
        SellerPayoutRequest.objects.filter(pk=payout_id, transfer_reference=reference).update(failure_reason=str(exc)[:240])
        raise
    except NotchPayRejected as exc:
        with transaction.atomic():
            payout = SellerPayoutRequest.objects.select_for_update().get(pk=payout_id)
            if payout.status == SellerPayoutRequest.Status.PROCESSING and payout.transfer_reference == reference and not payout.provider_transfer_id:
                payout.status = SellerPayoutRequest.Status.FAILED
                payout.failure_reason = str(exc)[:240]
                payout.save(update_fields=("status", "failure_reason", "updated_at"))
                _release_payout_earnings(payout)
        raise
    transfer = _notchpay_transfer(response)
    if not transfer:
        SellerPayoutRequest.objects.filter(pk=payout_id, transfer_reference=reference).update(
            failure_reason="Reponse de transfert illisible; statut a verifier par reference avant toute reprise."
        )
        raise NotchPayUnavailable("Reponse de transfert absente; la demande reste en verification et ne doit pas etre renvoyee.")
    return _save_notchpay_transfer_state(payout_id, transfer, response)


def refresh_notchpay_transfer(payout_id):
    payout = SellerPayoutRequest.objects.get(pk=payout_id)
    if payout.status != SellerPayoutRequest.Status.PROCESSING or not payout.transfer_reference:
        raise NotchPayRejected("Cette demande n'a pas de transfert Notch Pay a verifier.")
    lookup = payout.provider_transfer_id or payout.transfer_reference
    encoded = urllib.parse.quote(lookup, safe="")
    response = notchpay_request(f"/transfers/{encoded}", transfer_auth=True)
    transfer = _notchpay_transfer(response)
    if not transfer:
        raise NotchPayUnavailable("Notch Pay n'a pas retourne le detail du transfert.")
    return _save_notchpay_transfer_state(payout_id, transfer, response)


def verify_notchpay_transfer_webhook(request_body, signature):
    secret = getattr(settings, "NOTCHPAY_TRANSFER_WEBHOOK_SECRET", "")
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode("utf-8"), request_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def create_notchpay_checkout(payment, *, callback_url, customer_name, customer_email):
    description = f"Commande ZENOBEGLOBE {payment.order.number}" if payment.order_id else f"Billet ZENOBEGLOBE {payment.event_reservation.event.title}"
    response = notchpay_request("/payments", method="POST", payload={
        "amount": payment.amount_fcfa,
        "currency": "XAF",
        "customer": {"name": customer_name, "email": customer_email},
        "description": description,
        "callback": callback_url,
        "reference": payment.reference,
    })
    data = response.get("data") if isinstance(response.get("data"), dict) else response
    checkout_url = response.get("authorization_url") or data.get("authorization_url")
    parsed = urllib.parse.urlparse(checkout_url or "")
    if parsed.scheme != "https" or parsed.hostname != "pay.notchpay.co":
        raise NotchPayUnavailable("Notch Pay n'a pas fourni de lien de paiement sécurisé reconnu.")
    return checkout_url, response


def verify_notchpay_payment(reference):
    encoded_reference = urllib.parse.quote(reference, safe="")
    response = notchpay_request(f"/payments/{encoded_reference}")
    return _notchpay_transaction(response)


@transaction.atomic
def confirm_verified_payment(*, transaction_id, reference, provider_transaction_id, amount, currency, response_data=None):
    """Idempotently grant the order only after a provider adapter verified it."""
    payment = PaymentTransaction.objects.select_for_update().select_related("order__user", "event_reservation__user", "event_reservation__event").get(pk=transaction_id)
    if bool(payment.order_id) == bool(payment.event_reservation_id):
        raise PaymentVerificationError("La transaction doit correspondre à une seule commande ou réservation.")
    if payment.order_id:
        order = Order.objects.select_for_update().get(pk=payment.order_id)
        reservation = None
        expected_amount = order.total_fcfa
        target_is_pending = order.status == Order.Status.PENDING_PAYMENT
        target_is_paid = order.payment_status == Order.PaymentStatus.PAID and order.status == Order.Status.CONFIRMED
        customer = order.user
    else:
        reservation = EventReservation.objects.select_for_update().select_related("event", "user").get(pk=payment.event_reservation_id)
        order = None
        expected_amount = reservation.event.ticket_price
        target_is_pending = reservation.status == EventReservation.Status.PENDING_PAYMENT
        target_is_paid = reservation.payment_status == EventReservation.PaymentStatus.PAID and reservation.status == EventReservation.Status.CONFIRMED
        customer = reservation.user

    if payment.reference != reference:
        raise PaymentVerificationError("La référence de paiement ne correspond pas.")
    if currency != "XAF" or payment.currency != currency:
        raise PaymentVerificationError("La devise du paiement ne correspond pas à XAF.")
    if int(amount) != payment.amount_fcfa or int(amount) != expected_amount:
        raise PaymentVerificationError("Le montant payé ne correspond pas au montant de la commande.")

    if payment.status == PaymentTransaction.Status.SUCCEEDED and target_is_paid:
        return payment, False
    if not target_is_pending:
        raise PaymentVerificationError("Cette commande ou réservation n'est plus en attente de paiement.")

    now = timezone.now()
    payment.status = PaymentTransaction.Status.SUCCEEDED
    payment.provider_transaction_id = provider_transaction_id
    payment.response_data = response_data or {}
    payment.failure_reason = ""
    payment.verified_at = now
    payment.save(update_fields=("status", "provider_transaction_id", "response_data", "failure_reason", "verified_at", "updated_at"))

    if order:
        order.status = Order.Status.CONFIRMED
        order.payment_status = Order.PaymentStatus.PAID
        order.save(update_fields=("status", "payment_status", "updated_at"))
        for item in order.items.filter(course__isnull=False).select_related("course"):
            Enrollment.objects.get_or_create(user=order.user, course=item.course)
        subject = f"Paiement confirmé - commande {order.number}"
    else:
        reservation.status = EventReservation.Status.CONFIRMED
        reservation.payment_status = EventReservation.PaymentStatus.PAID
        reservation.save(update_fields=("status", "payment_status", "updated_at"))
        subject = f"Billet confirmé - {reservation.event.title}"

    record_creator_earnings(payment)

    if customer.email:
        message = "Votre paiement est confirmé. Retrouvez vos achats dans votre historique." if order else f"Votre billet pour {reservation.event.title} est confirmé."
        transaction.on_commit(lambda: send_mail(
            subject, message, None, [customer.email], fail_silently=True,
        ))
    return payment, True


@transaction.atomic
def record_payment_failure(*, transaction_id, reason, response_data=None, status=PaymentTransaction.Status.FAILED):
    """Record a failed attempt without granting access or cancelling the order."""
    payment = PaymentTransaction.objects.select_for_update().get(pk=transaction_id)
    order = Order.objects.select_for_update().get(pk=payment.order_id) if payment.order_id else None
    reservation = EventReservation.objects.select_for_update().get(pk=payment.event_reservation_id) if payment.event_reservation_id else None
    if payment.status in (PaymentTransaction.Status.SUCCEEDED, PaymentTransaction.Status.REFUNDED):
        return payment, False
    if status not in (PaymentTransaction.Status.FAILED, PaymentTransaction.Status.CANCELLED):
        raise ValueError("Statut d'échec non autorisé.")
    payment.status = status
    payment.failure_reason = (reason or "Paiement refusé")[:240]
    payment.response_data = response_data or {}
    payment.save(update_fields=("status", "failure_reason", "response_data", "updated_at"))
    if order and order.status == Order.Status.PENDING_PAYMENT:
        order.payment_status = Order.PaymentStatus.FAILED
        order.save(update_fields=("payment_status", "updated_at"))
    if reservation and reservation.status == EventReservation.Status.PENDING_PAYMENT:
        reservation.payment_status = EventReservation.PaymentStatus.FAILED
        reservation.save(update_fields=("payment_status", "updated_at"))
    return payment, True
