import hashlib
import hmac
import json
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.core.mail import send_mail
from django.http import FileResponse, Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify
from uuid import uuid4
from urllib.parse import quote
from django.contrib.auth.views import redirect_to_login
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from pathlib import Path
from datetime import timedelta
from django.core.paginator import Paginator

from apps.accounts.models import User
from .forms import AssessmentAttemptForm, AssessmentQuestionFormSet, AssessmentStudioForm, CourseModuleStudioForm, CourseStudioForm, DigitalProductForm, DigitalProductReviewForm, EnrollmentStudioForm, EventStudioForm, CreatorEventStudioForm, LessonResourceStudioForm, LessonStudioForm, ProjectReviewForm, ProjectSubmissionForm, SellerApplicationForm, SellerApplicationReviewForm, SellerPayoutRequestForm, StaffCourseStudioForm, UserManagementForm
from .models import Assessment, AssessmentAttempt, Certificate, CommissionRule, CreatorEarning, Course, CourseModule, DigitalProduct, DigitalProductStatusHistory, Enrollment, Event, EventReservation, Lesson, LessonProgress, LessonResource, Order, OrderItem, PaymentTransaction, PaymentWebhookEvent, PromoCode, ProjectSubmission, SellerApplication, SellerPayoutRequest
from .payments import resolve_creator_commission_rule
from .payments import NotchPayError, NotchPayRejected, NotchPayUnavailable, PaymentVerificationError, confirm_verified_payment, create_notchpay_checkout, initiate_notchpay_transfer, refresh_notchpay_transfer, record_payment_failure, verify_notchpay_payment, verify_notchpay_transfer_webhook


def home(request):
    published = Course.objects.filter(is_published=True).select_related("instructor")
    popular_courses = published.annotate(enrollment_count=Count("enrollments")).order_by("-enrollment_count", "-created_at")[:4]
    recommended_courses = published.annotate(enrollment_count=Count("enrollments")).order_by("-enrollment_count", "-updated_at")[:4]
    featured_creators = User.objects.filter(
        role=User.Role.INSTRUCTOR,
    ).filter(
        Q(teaching_courses__is_published=True) | Q(marketplace_products__is_published=True)
    ).annotate(
        course_count=Count("teaching_courses", filter=Q(teaching_courses__is_published=True), distinct=True),
        product_count=Count("marketplace_products", filter=Q(marketplace_products__is_published=True), distinct=True),
    ).distinct().order_by("-course_count", "-product_count", "username")[:4]
    return render(request, "public/home.html", {
        "categories": Course.Category.choices,
        "popular_courses": popular_courses,
        "newest_courses": published.filter(is_new=True).order_by("-created_at")[:4],
        "recommended_courses": recommended_courses,
        "featured_creators": featured_creators,
        "free_courses": published.filter(price_fcfa=0).order_by("-created_at")[:4],
        "free_products": DigitalProduct.objects.filter(is_published=True, is_external=False, price_fcfa=0).order_by("-is_featured", "-created_at")[:4],
        "popular_products": DigitalProduct.objects.filter(is_published=True, is_external=False).order_by("-views_count", "-is_featured", "-created_at")[:4],
        "newest_products": DigitalProduct.objects.filter(is_published=True, is_new=True, is_external=False).order_by("-created_at")[:4],
        "recommended_books": DigitalProduct.objects.filter(is_published=True, is_external=True, product_type=DigitalProduct.ProductType.BOOK).order_by("-is_featured", "title")[:4],
        "upcoming_events": Event.objects.filter(is_published=True, starts_at__gte=timezone.now()).order_by("starts_at")[:3],
    })


def course_list(request):
    courses = Course.objects.filter(is_published=True)
    selected_category = request.GET.get("categorie", "")
    search_query = request.GET.get("q", "").strip()
    valid_categories = {value for value, _label in Course.Category.choices}
    if selected_category in valid_categories:
        courses = courses.filter(category=selected_category)
    else:
        selected_category = ""
    if search_query:
        courses = courses.filter(Q(title__icontains=search_query) | Q(short_description__icontains=search_query) | Q(description__icontains=search_query))
    creator_id = request.GET.get("createur", "").strip()
    if creator_id.isdigit():
        courses = courses.filter(instructor_id=int(creator_id))
    free_only = request.GET.get("gratuit") == "1"
    if free_only:
        courses = courses.filter(price_fcfa=0)
    return render(request, "courses/list.html", {"courses": courses, "categories": Course.Category.choices, "selected_category": selected_category, "search_query": search_query, "free_only": free_only})


def marketplace_list(request):
    courses = Course.objects.filter(is_published=True).select_related("instructor").annotate(popularity_value=Count("enrollments", distinct=True))
    products = DigitalProduct.objects.filter(is_published=True).select_related("creator").annotate(popularity_value=F("views_count"))
    search_query = request.GET.get("q", "").strip()
    selected_category = request.GET.get("categorie", "")
    selected_type = request.GET.get("type", "")
    price_mode = request.GET.get("prix", "all")
    if request.GET.get("gratuit") == "1":
        price_mode = "free"
    if price_mode not in {"all", "free", "paid"}:
        price_mode = "all"
    creator_id = request.GET.get("createur", "").strip()
    selected_level = request.GET.get("niveau", "")
    sort_by = request.GET.get("tri", "newest")
    valid_categories = {value for value, _label in Course.Category.choices}
    valid_types = {value for value, _label in DigitalProduct.ProductType.choices}
    valid_levels = {value for value, _label in Course.Level.choices}
    sort_options = {
        "newest": "Date : plus récentes",
        "oldest": "Date : plus anciennes",
        "popular": "Popularité",
        "price_asc": "Prix : croissant",
        "price_desc": "Prix : décroissant",
    }
    if sort_by not in sort_options:
        sort_by = "newest"
    min_price_raw = request.GET.get("prix_min", "").strip()
    max_price_raw = request.GET.get("prix_max", "").strip()
    min_price = int(min_price_raw) if min_price_raw.isdigit() else None
    max_price = int(max_price_raw) if max_price_raw.isdigit() else None
    price_error = bool(min_price is not None and max_price is not None and min_price > max_price)
    if search_query:
        courses = courses.filter(Q(title__icontains=search_query) | Q(short_description__icontains=search_query) | Q(description__icontains=search_query))
        products = products.filter(Q(title__icontains=search_query) | Q(short_description__icontains=search_query) | Q(description__icontains=search_query))
    if selected_category in valid_categories:
        courses = courses.filter(category=selected_category)
        products = products.filter(category=selected_category)
    else:
        selected_category = ""
    if selected_type == "formation":
        products = products.none()
    elif selected_type in valid_types:
        courses = courses.none()
        products = products.filter(product_type=selected_type)
    elif selected_type:
        selected_type = ""
    if selected_level in valid_levels:
        courses = courses.filter(level=selected_level)
        products = products.none()
    else:
        selected_level = ""
    if price_mode == "free":
        courses = courses.filter(price_fcfa=0)
        products = products.filter(price_fcfa=0, is_external=False)
    elif price_mode == "paid":
        courses = courses.filter(price_fcfa__gt=0)
        products = products.filter(price_fcfa__gt=0, is_external=False)
    if not price_error and (min_price is not None or max_price is not None):
        price_filters = {}
        if min_price is not None:
            price_filters["price_fcfa__gte"] = min_price
        if max_price is not None:
            price_filters["price_fcfa__lte"] = max_price
        courses = courses.filter(**price_filters)
        products = products.filter(is_external=False, **price_filters)
    if creator_id.isdigit():
        courses = courses.filter(instructor_id=int(creator_id))
        products = products.filter(creator_id=int(creator_id))
    else:
        creator_id = ""

    offers = []
    for course in courses:
        course.catalog_kind = "formation"
        course.catalog_price = course.price_fcfa
        course.catalog_popularity = course.popularity_value
        course.catalog_created_at = course.created_at
        offers.append(course)
    for product in products:
        product.catalog_kind = "product"
        product.catalog_price = product.price_fcfa
        product.catalog_popularity = product.popularity_value
        product.catalog_created_at = product.created_at
        offers.append(product)
    if sort_by == "popular":
        offers.sort(key=lambda offer: (offer.catalog_popularity, getattr(offer, "is_featured", False), offer.catalog_created_at), reverse=True)
    elif sort_by == "price_asc":
        offers.sort(key=lambda offer: (getattr(offer, "is_external", False), offer.catalog_price, -offer.catalog_created_at.timestamp()))
    elif sort_by == "price_desc":
        offers.sort(key=lambda offer: (getattr(offer, "is_external", False), -offer.catalog_price, -offer.catalog_created_at.timestamp()))
    elif sort_by == "oldest":
        offers.sort(key=lambda offer: offer.catalog_created_at)
    else:
        offers.sort(key=lambda offer: offer.catalog_created_at, reverse=True)

    paginator = Paginator(offers, 12)
    page_obj = paginator.get_page(request.GET.get("page"))
    pagination_params = request.GET.copy()
    pagination_params.pop("page", None)
    creators = User.objects.filter(role=User.Role.INSTRUCTOR).filter(
        Q(teaching_courses__is_published=True) | Q(marketplace_products__is_published=True)
    ).distinct().order_by("first_name", "last_name", "username")
    return render(request, "marketplace/list.html", {
        "offers": page_obj.object_list,
        "page_obj": page_obj,
        "total_offer_count": paginator.count,
        "categories": Course.Category.choices,
        "product_types": DigitalProduct.ProductType.choices,
        "levels": Course.Level.choices,
        "creators": creators,
        "selected_category": selected_category,
        "selected_type": selected_type,
        "selected_level": selected_level,
        "selected_creator": creator_id,
        "search_query": search_query,
        "price_mode": price_mode,
        "min_price": min_price_raw if min_price is not None else "",
        "max_price": max_price_raw if max_price is not None else "",
        "price_error": price_error,
        "sort_by": sort_by,
        "sort_options": sort_options.items(),
        "pagination_query": pagination_params.urlencode(),
    })


def _make_cart_entry(kind, offer):
    offer.cart_kind = kind
    offer.cart_key = f"{kind}-{offer.pk}"
    offer.cart_title = offer.title
    offer.cart_type_display = "Formation" if kind == "course" else offer.get_product_type_display()
    offer.cart_category_display = offer.get_category_display()
    offer.cart_summary = offer.short_description
    offer.cart_price_fcfa = offer.price_fcfa
    if kind == "course":
        offer.cart_url = reverse("course_detail", kwargs={"slug": offer.slug})
        offer.cart_image_url = offer.image_url
    else:
        offer.cart_url = reverse("digital_product_detail", kwargs={"slug": offer.slug})
        offer.cart_image_url = offer.cover_image.url if offer.cover_image else offer.image_url
    return offer


def _cart_items(request):
    raw_keys = request.session.get("marketplace_cart", [])
    keys = []
    for value in raw_keys if isinstance(raw_keys, list) else []:
        if isinstance(value, int) or (isinstance(value, str) and value.isdigit()):
            kind, raw_id = "product", value
        elif isinstance(value, str) and "-" in value:
            kind, raw_id = value.split("-", 1)
        else:
            continue
        if kind not in {"product", "course"}:
            continue
        try:
            keys.append((kind, int(raw_id)))
        except (TypeError, ValueError):
            continue
    product_ids = [pk for kind, pk in keys if kind == "product"]
    course_ids = [pk for kind, pk in keys if kind == "course"]
    product_query = DigitalProduct.objects.filter(pk__in=product_ids, is_published=True, is_external=False).exclude(
        product_type=DigitalProduct.ProductType.SERVICE,
    ).select_related("creator")
    course_query = Course.objects.filter(pk__in=course_ids, is_published=True).select_related("instructor")
    if request.user.is_authenticated:
        product_query = product_query.exclude(creator=request.user)
        course_query = course_query.exclude(instructor=request.user).exclude(pk__in=Enrollment.objects.filter(user=request.user).values("course_id"))
    products = {item.pk: item for item in product_query}
    courses = {item.pk: item for item in course_query.distinct()}
    entries = []
    clean_keys = []
    seen = set()
    for kind, pk in keys:
        key = f"{kind}-{pk}"
        if key in seen:
            continue
        offer = products.get(pk) if kind == "product" else courses.get(pk)
        if offer is None:
            continue
        seen.add(key)
        clean_keys.append(key)
        entries.append(_make_cart_entry(kind, offer))
    if clean_keys != raw_keys:
        request.session["marketplace_cart"] = clean_keys
        request.session.modified = True
    return entries


def _cart_subtotal(items):
    return sum(item.cart_price_fcfa for item in items)

def _cart_promo(request, subtotal, lock=False):
    code = request.session.get("marketplace_promo", "").strip().upper()
    if not code:
        return None, 0
    query = PromoCode.objects.select_for_update() if lock else PromoCode.objects
    promo = query.filter(code__iexact=code).first()
    if not promo or subtotal <= 0 or not promo.is_valid_for(subtotal):
        return None, 0
    return promo, promo.discount_for(subtotal)


def digital_product_detail(request, slug):
    product = get_object_or_404(DigitalProduct.objects.select_related("creator"), slug=slug, is_published=True)
    viewed_ids = request.session.get("marketplace_product_views", [])
    if product.pk not in viewed_ids:
        DigitalProduct.objects.filter(pk=product.pk).update(views_count=F("views_count") + 1)
        request.session["marketplace_product_views"] = (viewed_ids + [product.pk])[-100:]
    return render(request, "marketplace/product_detail.html", {"product": product, "in_cart": f"product-{product.pk}" in request.session.get("marketplace_cart", []) or product.pk in request.session.get("marketplace_cart", [])})


@require_POST
def cart_add(request, product_id):
    product = DigitalProduct.objects.filter(pk=product_id, is_published=True, is_external=False).exclude(
        product_type=DigitalProduct.ProductType.SERVICE,
    ).first()
    if product is None:
        raise Http404
    if request.user.is_authenticated and product.creator_id == request.user.pk:
        messages.error(request, "Vous ne pouvez pas commander votre propre publication.")
        return redirect("digital_product_detail", slug=product.slug)
    key = f"product-{product.pk}"
    cart_keys = request.session.get("marketplace_cart", [])
    if not isinstance(cart_keys, list):
        cart_keys = []
    if key not in [str(value) for value in cart_keys] and product.pk not in cart_keys:
        cart_keys.append(key)
    request.session["marketplace_cart"] = cart_keys
    request.session.modified = True
    messages.success(request, "L'offre a \u00e9t\u00e9 ajout\u00e9e au panier.")
    return redirect("cart_detail")


@login_required
@require_POST
def cart_add_course(request, course_id):
    course = Course.objects.filter(pk=course_id, is_published=True).first()
    if course is None:
        raise Http404
    if course.instructor_id == request.user.pk:
        messages.error(request, "Vous ne pouvez pas acheter votre propre formation.")
        return redirect("course_detail", slug=course.slug)
    if Enrollment.objects.filter(user=request.user, course=course).exists():
        messages.info(request, "Vous \u00eates d\u00e9j\u00e0 inscrit \u00e0 cette formation.")
        return redirect("course_detail", slug=course.slug)
    key = f"course-{course.pk}"
    cart_keys = request.session.get("marketplace_cart", [])
    if not isinstance(cart_keys, list):
        cart_keys = []
    if key not in [str(value) for value in cart_keys]:
        cart_keys.append(key)
    request.session["marketplace_cart"] = cart_keys
    request.session.modified = True
    messages.success(request, "La formation a \u00e9t\u00e9 ajout\u00e9e au panier.")
    return redirect("cart_detail")

@require_POST
def cart_remove(request, product_id):
    request.session["marketplace_cart"] = [value for value in request.session.get("marketplace_cart", []) if str(value) not in {str(product_id), f"product-{product_id}"}]
    request.session.pop("marketplace_promo", None)
    request.session.modified = True
    messages.success(request, "L'offre a \u00e9t\u00e9 supprim\u00e9e du panier.")
    return redirect("cart_detail")


@require_POST
def cart_remove_course(request, course_id):
    request.session["marketplace_cart"] = [value for value in request.session.get("marketplace_cart", []) if str(value) not in {str(course_id), f"course-{course_id}"}]
    request.session.pop("marketplace_promo", None)
    request.session.modified = True
    messages.success(request, "La formation a \u00e9t\u00e9 retir\u00e9e du panier.")
    return redirect("cart_detail")


def cart_detail(request):
    products = _cart_items(request)
    subtotal = _cart_subtotal(products)
    promo, discount = _cart_promo(request, subtotal)
    return render(request, "marketplace/cart.html", {
        "products": products, "subtotal": subtotal, "promo": promo,
        "discount": discount, "total": max(subtotal - discount, 0),
        "promo_code": request.session.get("marketplace_promo", "") if promo else "",
    })


@require_POST
def cart_apply_promo(request):
    products = _cart_items(request)
    code = request.POST.get("code", "").strip().upper()
    subtotal = _cart_subtotal(products)
    promo = PromoCode.objects.filter(code__iexact=code).first() if code else None
    if not promo or subtotal <= 0 or not promo.is_valid_for(subtotal):
        request.session.pop("marketplace_promo", None)
        messages.error(request, "Ce code promo est invalide, expir\u00e9 ou ne remplit pas les conditions du panier.")
    else:
        request.session["marketplace_promo"] = promo.code
        messages.success(request, "Le code promo a \u00e9t\u00e9 appliqu\u00e9.")
    request.session.modified = True
    return redirect("cart_detail")


@login_required
@require_POST
def cart_confirm_order(request):
    items = _cart_items(request)
    if not items:
        messages.error(request, "Votre panier est vide ou ne contient plus d'offres disponibles.")
        return redirect("cart_detail")
    with transaction.atomic():
        keys = [item.cart_key for item in items]
        product_ids = [int(key.split("-", 1)[1]) for key in keys if key.startswith("product-")]
        course_ids = [int(key.split("-", 1)[1]) for key in keys if key.startswith("course-")]
        current_products = list(DigitalProduct.objects.select_for_update().filter(
            pk__in=product_ids, is_published=True, is_external=False,
        ).exclude(product_type=DigitalProduct.ProductType.SERVICE).exclude(creator=request.user))
        current_courses = list(Course.objects.select_for_update().filter(
            pk__in=course_ids, is_published=True,
        ).exclude(instructor=request.user).exclude(pk__in=Enrollment.objects.filter(user=request.user).values("course_id")))
        current_by_key = {f"product-{item.pk}": _make_cart_entry("product", item) for item in current_products}
        current_by_key.update({f"course-{item.pk}": _make_cart_entry("course", item) for item in current_courses})
        previous_by_key = {item.cart_key: item for item in items}
        refreshed = [current_by_key[key] for key in keys if key in current_by_key]
        if not refreshed:
            request.session["marketplace_cart"] = []
            request.session.pop("marketplace_promo", None)
            messages.error(request, "Les offres de votre panier ne sont plus disponibles.")
            return redirect("cart_detail")
        prices_changed = any(key not in previous_by_key or previous_by_key[key].cart_price_fcfa != current_by_key[key].cart_price_fcfa for key in current_by_key)
        if set(current_by_key) != set(previous_by_key) or prices_changed:
            request.session["marketplace_cart"] = [item.cart_key for item in refreshed]
            request.session.modified = True
            messages.error(request, "Une offre ou son prix a chang\u00e9. V\u00e9rifiez \u00e0 nouveau votre panier avant de confirmer.")
            return redirect("cart_detail")
        items = refreshed
        subtotal = _cart_subtotal(items)
        promo, discount = _cart_promo(request, subtotal, lock=True)
        if request.session.get("marketplace_promo") and not promo:
            request.session.pop("marketplace_promo", None)
            messages.error(request, "Le code promo n'est plus valide pour ce panier. V\u00e9rifiez le total avant de confirmer.")
            return redirect("cart_detail")
        total = max(subtotal - discount, 0)
        order = Order.objects.create(
            number=uuid4().hex[:12].upper(), user=request.user,
            status=Order.Status.CONFIRMED if total == 0 else Order.Status.PENDING_PAYMENT,
            payment_status=Order.PaymentStatus.NOT_REQUIRED if total == 0 else Order.PaymentStatus.PENDING,
            subtotal_fcfa=subtotal, discount_fcfa=discount, total_fcfa=total,
            promo_code=promo.code if promo else "",
        )
        OrderItem.objects.bulk_create([OrderItem(
            order=order,
            product=item if item.cart_kind == "product" else None,
            course=item if item.cart_kind == "course" else None,
            product_title=item.cart_title,
            unit_price_fcfa=item.cart_price_fcfa, quantity=1,
        ) for item in items])
        if total == 0:
            for item in items:
                if item.cart_kind == "course":
                    Enrollment.objects.get_or_create(user=request.user, course=item)
        if promo:
            promo.use_count += 1
            promo.save(update_fields=("use_count",))
    request.session["marketplace_cart"] = []
    request.session.pop("marketplace_promo", None)
    request.session.modified = True
    if order.total_fcfa:
        messages.info(request, "Commande enregistree. Ouvrez WhatsApp depuis le detail de commande; l'acces sera active apres confirmation manuelle.")
    else:
        messages.success(request, "Votre commande gratuite est confirm\u00e9e. Vos formations et fichiers sont disponibles.")
        if request.user.email:
            send_mail(f"Commande confirm\u00e9e {order.number}", "Votre commande est confirm\u00e9e. Retrouvez vos achats depuis votre historique.", None, [request.user.email], fail_silently=True)
    return redirect("order_detail", order_number=order.number)

@login_required
def order_history(request):
    orders = Order.objects.filter(user=request.user).prefetch_related("items").order_by("-created_at")
    return render(request, "marketplace/order_history.html", {"orders": orders})


@login_required
def order_detail(request, order_number):
    order = get_object_or_404(Order.objects.prefetch_related("items__product", "payment_transactions"), number=order_number, user=request.user)
    return render(request, "marketplace/order_detail.html", {"order": order})


WHATSAPP_PAYMENT_NUMBER = "237655410129"


def _start_whatsapp_payment(request, *, order=None, reservation=None):
    if bool(order) == bool(reservation):
        raise ValueError("A WhatsApp payment must target exactly one order or reservation.")
    with transaction.atomic():
        if order:
            target = get_object_or_404(Order.objects.select_for_update(), pk=order.pk)
            if target.status != Order.Status.PENDING_PAYMENT or target.total_fcfa <= 0:
                messages.error(request, "Cette commande ne peut pas etre payee.")
                return redirect("order_detail", order_number=target.number)
            active = PaymentTransaction.objects.filter(order=target, provider="whatsapp-manual", status__in=(PaymentTransaction.Status.PENDING, PaymentTransaction.Status.PROCESSING)).order_by("-created_at").first()
            amount = target.total_fcfa
            label = f"Commande {target.number}"
        else:
            target = get_object_or_404(EventReservation.objects.select_for_update().select_related("event"), pk=reservation.pk)
            if target.status != EventReservation.Status.PENDING_PAYMENT or target.payment_status not in (EventReservation.PaymentStatus.PENDING, EventReservation.PaymentStatus.FAILED):
                messages.error(request, "Cette reservation ne peut pas etre payee.")
                return redirect("event_detail", slug=target.event.slug)
            active = PaymentTransaction.objects.filter(event_reservation=target, provider="whatsapp-manual", status__in=(PaymentTransaction.Status.PENDING, PaymentTransaction.Status.PROCESSING)).order_by("-created_at").first()
            amount = target.event.ticket_price
            label = f"Billet {target.event.title} - reservation {target.pk}"
        if not active:
            PaymentTransaction.objects.create(
                order=target if order else None,
                event_reservation=target if reservation else None,
                provider="whatsapp-manual", reference=f"WA-{uuid4().hex[:24].upper()}",
                amount_fcfa=amount, currency="XAF", status=PaymentTransaction.Status.PENDING,
                request_data={"channel": "whatsapp", "recipient": WHATSAPP_PAYMENT_NUMBER},
            )
        buyer_name = request.user.get_full_name() or request.user.username
        message = f"Bonjour ZENOBEGLOBE, je souhaite payer {label}. Montant : {amount} FCFA. Acheteur : {buyer_name}. Je vous enverrai la preuve de paiement dans cette conversation."
    return redirect(f"https://wa.me/{WHATSAPP_PAYMENT_NUMBER}?text={quote(message)}")


def _confirm_whatsapp_payment(request, *, order=None, reservation=None):
    if bool(order) == bool(reservation):
        raise ValueError("Confirm exactly one order or reservation.")
    with transaction.atomic():
        if order:
            target = get_object_or_404(Order.objects.select_for_update(), pk=order.pk)
            if target.status == Order.Status.CONFIRMED and target.payment_status == Order.PaymentStatus.PAID:
                return False
            if target.status != Order.Status.PENDING_PAYMENT or target.total_fcfa <= 0:
                raise PaymentVerificationError("Cette commande n'est plus en attente de paiement.")
            amount = target.total_fcfa
            payments = PaymentTransaction.objects.filter(order=target, provider="whatsapp-manual")
        else:
            target = get_object_or_404(EventReservation.objects.select_for_update().select_related("event"), pk=reservation.pk)
            if target.status == EventReservation.Status.CONFIRMED and target.payment_status == EventReservation.PaymentStatus.PAID:
                return False
            if target.status != EventReservation.Status.PENDING_PAYMENT or target.event.ticket_price <= 0:
                raise PaymentVerificationError("Cette reservation n'est plus en attente de paiement.")
            amount = target.event.ticket_price
            payments = PaymentTransaction.objects.filter(event_reservation=target, provider="whatsapp-manual")
        payment = payments.filter(status__in=(PaymentTransaction.Status.PENDING, PaymentTransaction.Status.PROCESSING)).order_by("-created_at").first()
        if not payment:
            payment = PaymentTransaction.objects.create(
                order=target if order else None,
                event_reservation=target if reservation else None,
                provider="whatsapp-manual", reference=f"WA-{uuid4().hex[:24].upper()}",
                amount_fcfa=amount, currency="XAF", status=PaymentTransaction.Status.PENDING,
                request_data={"channel": "whatsapp", "recipient": WHATSAPP_PAYMENT_NUMBER},
            )
        confirm_verified_payment(
            transaction_id=payment.pk, reference=payment.reference,
            provider_transaction_id=f"wa-admin-{request.user.pk}-{uuid4().hex[:12]}",
            amount=amount, currency="XAF",
            response_data={"channel": "whatsapp", "manual_confirmation": True,
                "confirmed_by_user_id": request.user.pk,
                "external_reference": request.POST.get("payment_reference", "").strip()[:100]},
        )
        return True


@login_required
@require_POST
def start_order_payment(request, order_number):
    order = get_object_or_404(Order, number=order_number, user=request.user)
    if order.status != Order.Status.PENDING_PAYMENT or order.total_fcfa <= 0:
        messages.error(request, "Cette commande ne peut pas être payée.")
        return redirect("order_detail", order_number=order.number)
    return _start_whatsapp_payment(request, order=order)


@login_required
@require_POST
def start_event_payment(request, slug):
    reservation = get_object_or_404(EventReservation.objects.select_related("event"), event__slug=slug, user=request.user)
    if reservation.status != EventReservation.Status.PENDING_PAYMENT or reservation.event.starts_at <= timezone.now():
        messages.error(request, "Cette réservation ne peut pas être payée.")
        return redirect("event_detail", slug=slug)
    return _start_whatsapp_payment(request, reservation=reservation)


def _start_notchpay_checkout(request, *, order=None, reservation=None):
    if bool(order) == bool(reservation):
        return HttpResponse("Cible de paiement invalide.", status=400)
    target_url = ("order_detail", {"order_number": order.number}) if order else ("event_detail", {"slug": reservation.event.slug})
    if not settings.SITE_URL.startswith("https://"):
        messages.error(request, "Configurez SITE_URL avec l'adresse HTTPS publique du site avant d'activer Notch Pay.")
        return redirect(target_url[0], **target_url[1])
    user = order.user if order else reservation.user
    with transaction.atomic():
        if order:
            target = Order.objects.select_for_update().get(pk=order.pk)
            if target.status != Order.Status.PENDING_PAYMENT or target.total_fcfa <= 0:
                messages.error(request, "Cette commande ne peut plus être payée.")
                return redirect("order_detail", order_number=target.number)
            active_payments = PaymentTransaction.objects.filter(order=target, provider="notchpay")
            amount = target.total_fcfa
        else:
            target = EventReservation.objects.select_for_update().select_related("event", "user").get(pk=reservation.pk)
            if target.status != EventReservation.Status.PENDING_PAYMENT or target.event.starts_at <= timezone.now():
                messages.error(request, "Cette réservation ne peut plus être payée.")
                return redirect("event_detail", slug=target.event.slug)
            active_payments = PaymentTransaction.objects.filter(event_reservation=target, provider="notchpay")
            amount = target.event.ticket_price
        active = active_payments.filter(status__in=(PaymentTransaction.Status.PENDING, PaymentTransaction.Status.PROCESSING)).first()
        if active:
            if active.checkout_url:
                return redirect(active.checkout_url)
            messages.info(request, "La demande est en cours d'initialisation. Actualisez dans quelques instants.")
            return redirect(target_url[0], **target_url[1])
        payment = PaymentTransaction.objects.create(
            order=target if order else None,
            event_reservation=target if reservation else None,
            provider="notchpay",
            reference=f"ZG-{uuid4().hex.upper()}",
            amount_fcfa=amount,
            currency="XAF",
            status=PaymentTransaction.Status.PROCESSING,
            request_data={"customer_email": user.email},
        )

    callback_url = f"{settings.SITE_URL}{reverse('notchpay_callback')}"
    customer_name = user.get_full_name().strip() or user.username
    try:
        checkout_url, provider_response = create_notchpay_checkout(
            payment,
            callback_url=callback_url,
            customer_name=customer_name,
            customer_email=user.email,
        )
    except NotchPayRejected as exc:
        payment.status = PaymentTransaction.Status.FAILED
        payment.failure_reason = str(exc)[:240]
        payment.save(update_fields=("status", "failure_reason", "updated_at"))
        messages.error(request, str(exc))
        return redirect(target_url[0], **target_url[1])
    except NotchPayUnavailable as exc:
        payment.failure_reason = str(exc)[:240]
        payment.save(update_fields=("failure_reason", "updated_at"))
        messages.warning(request, str(exc))
        return redirect(target_url[0], **target_url[1])

    payment.status = PaymentTransaction.Status.PENDING
    payment.checkout_url = checkout_url
    payment.response_data = provider_response
    payment.failure_reason = ""
    payment.save(update_fields=("status", "checkout_url", "response_data", "failure_reason", "updated_at"))
    return redirect(checkout_url)

def _sync_notchpay_status(payment, provider_transaction):
    provider_reference = provider_transaction.get("reference")
    if provider_reference != payment.reference:
        raise PaymentVerificationError("La référence renvoyée par Notch Pay ne correspond pas.")
    status = str(provider_transaction.get("status", "")).lower()
    if status == "complete":
        confirm_verified_payment(
            transaction_id=payment.pk,
            reference=provider_reference,
            provider_transaction_id=str(provider_transaction.get("id", "")),
            amount=provider_transaction.get("amount", -1),
            currency=str(provider_transaction.get("currency", "")).upper(),
            response_data=provider_transaction,
        )
        return PaymentTransaction.Status.SUCCEEDED
    if status in ("failed", "cancelled", "canceled", "expired"):
        state = PaymentTransaction.Status.CANCELLED if status in ("cancelled", "canceled") else PaymentTransaction.Status.FAILED
        record_payment_failure(
            transaction_id=payment.pk,
            reason=f"Statut Notch Pay : {status}",
            response_data=provider_transaction,
            status=state,
        )
        return state
    payment.status = PaymentTransaction.Status.PROCESSING if status in ("processing", "pending", "accepted") else PaymentTransaction.Status.PENDING
    payment.response_data = provider_transaction
    payment.save(update_fields=("status", "response_data", "updated_at"))
    return payment.status


@require_GET
def notchpay_callback(request):
    reference = request.GET.get("reference", "")[:80]
    payment = PaymentTransaction.objects.select_related("order", "event_reservation__event").filter(provider="notchpay", reference=reference).first()
    if not payment:
        messages.error(request, "La référence du paiement est introuvable.")
        return redirect("order_history")
    try:
        provider_transaction = verify_notchpay_payment(payment.reference)
        result = _sync_notchpay_status(payment, provider_transaction)
    except (NotchPayError, PaymentVerificationError, ValueError) as exc:
        messages.warning(request, f"Le statut du paiement n’a pas pu être confirmé : {exc}")
        if payment.order_id:
            return redirect("order_detail", order_number=payment.order.number)
        return redirect("event_detail", slug=payment.event_reservation.event.slug)
    if result == PaymentTransaction.Status.SUCCEEDED:
        messages.success(request, "Paiement confirmé. Votre achat ou votre billet est disponible.")
    elif result in (PaymentTransaction.Status.FAILED, PaymentTransaction.Status.CANCELLED):
        messages.error(request, "Le paiement n'a pas abouti. Vous pouvez réessayer depuis votre achat.")
    else:
        messages.info(request, "Le paiement est encore en cours de traitement par Notch Pay.")
    if payment.order_id:
        return redirect("order_detail", order_number=payment.order.number)
    return redirect("event_detail", slug=payment.event_reservation.event.slug)


def _notchpay_event_reference(event):
    candidates = [event]
    for key in ("data", "transaction", "payment"):
        nested = event.get(key)
        if isinstance(nested, dict):
            candidates.append(nested)
            for nested_key in ("transaction", "payment"):
                sub = nested.get(nested_key)
                if isinstance(sub, dict):
                    candidates.append(sub)
    for candidate in candidates:
        reference = candidate.get("reference") or candidate.get("tx_ref")
        if reference:
            return str(reference)[:80]
    return ""


@csrf_exempt
@require_POST
def notchpay_webhook(request):
    hash_key = settings.NOTCHPAY_HASH_KEY
    signature = request.headers.get("x-notch-signature", "")
    if not hash_key:
        return HttpResponse("Webhook Notch Pay non configuré.", status=503)
    expected = hmac.new(hash_key.encode("utf-8"), request.body, hashlib.sha256).hexdigest()
    if not signature or not hmac.compare_digest(expected, signature):
        return HttpResponse("Signature invalide.", status=403)
    try:
        event = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return HttpResponse("Payload invalide.", status=400)
    if not isinstance(event, dict):
        return HttpResponse("Payload invalide.", status=400)

    event_type = str(event.get("type", "unknown"))[:80]
    reference = _notchpay_event_reference(event)
    event_id = event.get("id") or event.get("event_id")
    idempotency_key = str(event_id)[:160] if event_id else hashlib.sha256(request.body).hexdigest()
    webhook, created = PaymentWebhookEvent.objects.get_or_create(
        provider="notchpay",
        idempotency_key=idempotency_key,
        defaults={"payload": event},
    )
    if not created and webhook.processing_status in (PaymentWebhookEvent.ProcessingStatus.PROCESSED, PaymentWebhookEvent.ProcessingStatus.IGNORED):
        return HttpResponse("Notification déjà traitée.", status=200)
    if not reference:
        webhook.processing_status = PaymentWebhookEvent.ProcessingStatus.IGNORED
        webhook.error = "Référence absente de la notification."
        webhook.processed_at = timezone.now()
        webhook.save(update_fields=("processing_status", "error", "processed_at"))
        return HttpResponse("Notification ignorée.", status=200)
    payment = PaymentTransaction.objects.filter(provider="notchpay", reference=reference).first()
    if not payment:
        webhook.processing_status = PaymentWebhookEvent.ProcessingStatus.IGNORED
        webhook.error = "Aucune transaction locale ne correspond à cette référence."
        webhook.processed_at = timezone.now()
        webhook.save(update_fields=("processing_status", "error", "processed_at"))
        return HttpResponse("Notification ignorée.", status=200)
    webhook.transaction = payment
    webhook.save(update_fields=("transaction",))

    try:
        provider_transaction = verify_notchpay_payment(payment.reference)
        _sync_notchpay_status(payment, provider_transaction)
    except NotchPayUnavailable as exc:
        webhook.processing_status = PaymentWebhookEvent.ProcessingStatus.FAILED
        webhook.error = str(exc)[:240]
        webhook.save(update_fields=("processing_status", "error"))
        return HttpResponse("Vérification temporairement indisponible.", status=503)
    except (NotchPayError, PaymentVerificationError, ValueError) as exc:
        webhook.processing_status = PaymentWebhookEvent.ProcessingStatus.FAILED
        webhook.error = str(exc)[:240]
        webhook.processed_at = timezone.now()
        webhook.save(update_fields=("processing_status", "error", "processed_at"))
        return HttpResponse("Notification reçue mais transaction non validée.", status=200)

    webhook.processing_status = PaymentWebhookEvent.ProcessingStatus.PROCESSED
    webhook.error = ""
    webhook.processed_at = timezone.now()
    webhook.save(update_fields=("processing_status", "error", "processed_at"))
    return HttpResponse("Notification traitée.", status=200)


@login_required
@require_POST
def order_item_download(request, order_number, item_id):
    item = get_object_or_404(OrderItem.objects.select_related("product", "order"),
        pk=item_id, order__number=order_number, order__user=request.user,
        order__status=Order.Status.CONFIRMED)
    if not item.product or not item.product.file:
        raise Http404
    filename = Path(item.product.file.name).name
    return FileResponse(item.product.file.open("rb"), as_attachment=True, filename=filename)


def private_media_file(request, storage_path):
    """Stream a private Blob only after checking product or course access."""
    product = DigitalProduct.objects.filter(file=storage_path).select_related("creator").first()
    if product:
        is_owner = request.user.is_authenticated and (
            request.user.is_staff or request.user.is_superuser or product.creator_id == request.user.id
        )
        is_free_public = product.is_published and product.price_fcfa == 0
        has_order = request.user.is_authenticated and Order.objects.filter(
            user=request.user,
            status=Order.Status.CONFIRMED,
            items__product=product,
        ).exists()
        if not (is_owner or is_free_public or has_order):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path(), reverse("accounts:login"))
            return HttpResponseForbidden("L'achat confirmé de ce produit est requis.")
        return FileResponse(product.file.open("rb"), filename=Path(product.file.name).name)

    resource = LessonResource.objects.filter(file=storage_path).select_related(
        "lesson", "lesson__module__course"
    ).first()
    if not resource:
        raise Http404
    course = resource.lesson.module.course
    if not resource.lesson.is_preview and not _can_access_course(request.user, course):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), reverse("accounts:login"))
        return HttpResponseForbidden("Inscription à la formation requise.")
    return FileResponse(resource.file.open("rb"), as_attachment=True, filename=Path(resource.file.name).name)


@login_required
def staff_order_list(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    orders = Order.objects.select_related("user").prefetch_related("items").order_by("-created_at")[:500]
    return render(request, "studio/admin_orders.html", {"orders": orders})


@login_required
@require_POST
def staff_order_action(request, order_id):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    order = get_object_or_404(Order.objects.select_related("user"), pk=order_id)
    action = request.POST.get("action")
    if action == "confirm_whatsapp":
        try:
            changed = _confirm_whatsapp_payment(request, order=order)
            messages.success(request, "Paiement WhatsApp confirme; les achats sont accessibles." if changed else "Cette commande etait deja confirmee.")
        except PaymentVerificationError as exc:
            messages.error(request, str(exc))
    elif action == "cancel" and order.status == Order.Status.PENDING_PAYMENT:
        order.status = Order.Status.CANCELLED
        order.save(update_fields=("status", "updated_at"))
        order.payment_transactions.filter(status__in=(PaymentTransaction.Status.PENDING, PaymentTransaction.Status.PROCESSING)).update(status=PaymentTransaction.Status.CANCELLED, failure_reason="Commande annulee", updated_at=timezone.now())
        if order.promo_code:
            PromoCode.objects.filter(code=order.promo_code, use_count__gt=0).update(use_count=F("use_count") - 1)
        messages.success(request, "La commande a ete annulee.")
    return redirect("staff_order_list")



def _require_seller(request):
    return request.user.is_authenticated and request.user.role == User.Role.INSTRUCTOR


@login_required
def creator_finances(request):
    if not _require_seller(request):
        return HttpResponseForbidden()
    rows = CreatorEarning.objects.filter(creator=request.user).select_related("payment_transaction", "commission_rule", "payout_request")
    now = timezone.now()
    rows.filter(status=CreatorEarning.Status.CLEARING, available_at__lte=now).update(status=CreatorEarning.Status.AVAILABLE, updated_at=now)
    totals = rows.aggregate(gross=Sum("gross_amount_xaf"), commission=Sum("commission_amount_xaf"), net=Sum("net_amount_xaf"))
    available = sum(row.net_amount_xaf or 0 for row in rows.filter(status=CreatorEarning.Status.AVAILABLE))
    approved = SellerApplication.objects.filter(email__iexact=request.user.email, status=SellerApplication.Status.ACCEPTED).exists()
    return render(request, "marketplace/seller_finances.html", {
        "earnings": rows.order_by("-created_at")[:100], "payouts": SellerPayoutRequest.objects.filter(creator=request.user)[:30],
        "gross_total": totals["gross"] or 0, "commission_total": totals["commission"] or 0,
        "net_total": totals["net"] or 0, "available_total": available, "seller_approved": approved,
        "form": SellerPayoutRequestForm(),
    })


@login_required
@require_POST
def request_creator_payout(request):
    if not _require_seller(request):
        return HttpResponseForbidden()
    if not SellerApplication.objects.filter(email__iexact=request.user.email, status=SellerApplication.Status.ACCEPTED).exists():
        messages.error(request, "Votre statut vendeur doit ?tre valid? avant toute demande de reversement.")
        return redirect("creator_finances")
    form = SellerPayoutRequestForm(request.POST)
    if not form.is_valid():
        messages.error(request, "V?rifiez le nom du b?n?ficiaire, le num?ro et l'op?rateur.")
        return redirect("creator_finances")
    now = timezone.now()
    with transaction.atomic():
        earning_rows = list(CreatorEarning.objects.select_for_update().filter(creator=request.user).filter(
            Q(status=CreatorEarning.Status.AVAILABLE) | Q(status=CreatorEarning.Status.CLEARING, available_at__lte=now)
        ).order_by("created_at"))
        amount = sum(row.net_amount_xaf or 0 for row in earning_rows)
        if amount < 1:
            messages.error(request, "Aucun revenu n'est actuellement disponible pour un reversement.")
            return redirect("creator_finances")
        payout = form.save(commit=False)
        payout.creator, payout.amount_xaf = request.user, amount
        payout.save()
        CreatorEarning.objects.filter(pk__in=[row.pk for row in earning_rows]).update(
            status=CreatorEarning.Status.PAYOUT_PENDING, payout_request=payout, updated_at=now,
        )
    messages.success(request, "Demande enregistr?e. L'?quipe v?rifiera les conditions avant tout transfert.")
    return redirect("creator_finances")


@login_required
def staff_payout_console(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    earnings = CreatorEarning.objects.select_related("creator", "payment_transaction", "commission_rule", "payout_request").order_by("-created_at")
    return render(request, "studio/admin_payouts.html", {
        "payouts": SellerPayoutRequest.objects.select_related("creator", "reviewed_by").prefetch_related("earnings")[:200],
        "earnings": earnings[:200], "rules": CommissionRule.objects.select_related("creator")[:100],
        "pending_rules": earnings.filter(status__in=(CreatorEarning.Status.POLICY_PENDING, CreatorEarning.Status.SELLER_REVIEW)).count(),
        "notchpay_transfer_configured": bool(getattr(settings, "NOTCHPAY_PUBLIC_KEY", "") and getattr(settings, "NOTCHPAY_PRIVATE_KEY", "")),
        "notchpay_transfer_webhook_configured": bool(getattr(settings, "NOTCHPAY_TRANSFER_WEBHOOK_SECRET", "")),
        "notchpay_transfer_webhook_url": f"{settings.SITE_URL}{reverse('notchpay_transfer_webhook')}" if settings.SITE_URL else request.build_absolute_uri(reverse("notchpay_transfer_webhook")),
    })


@login_required
@require_POST
def staff_payout_action(request, payout_id):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    action = request.POST.get("action")
    now = timezone.now()
    with transaction.atomic():
        payout = get_object_or_404(SellerPayoutRequest.objects.select_for_update().select_related("creator"), pk=payout_id)
        payout.admin_note = request.POST.get("admin_note", "")[:500]
        payout.reviewed_by, payout.reviewed_at = request.user, now
        if action == "review" and payout.status == SellerPayoutRequest.Status.REQUESTED:
            payout.status = SellerPayoutRequest.Status.REVIEWING
        elif action in ("approve", "send") and payout.status in (SellerPayoutRequest.Status.REQUESTED, SellerPayoutRequest.Status.REVIEWING, SellerPayoutRequest.Status.APPROVED):
            if not SellerApplication.objects.filter(email__iexact=payout.creator.email, status=SellerApplication.Status.ACCEPTED).exists():
                messages.error(request, "Le statut vendeur n'est plus valide; le transfert est bloque.")
                return redirect("staff_payout_console")
            payout_earnings = payout.earnings.all()
            payout_total = payout_earnings.aggregate(total=Sum("net_amount_xaf"))["total"] or 0
            if not payout_earnings.exists() or payout_total != payout.amount_xaf or payout_earnings.exclude(status=CreatorEarning.Status.PAYOUT_PENDING).exists():
                messages.error(request, "Le montant ou les revenus reserves ne correspondent plus; le transfert est bloque.")
                return redirect("staff_payout_console")
            payout.status = SellerPayoutRequest.Status.APPROVED
        elif action == "refresh" and payout.status == SellerPayoutRequest.Status.PROCESSING:
            pass
        elif action == "reject" and payout.status in (SellerPayoutRequest.Status.REQUESTED, SellerPayoutRequest.Status.REVIEWING, SellerPayoutRequest.Status.APPROVED):
            payout.status = SellerPayoutRequest.Status.REJECTED
            payout.failure_reason = request.POST.get("failure_reason", "")[:240]
            payout.earnings.filter(status=CreatorEarning.Status.PAYOUT_PENDING).update(
                status=CreatorEarning.Status.AVAILABLE, payout_request=None, paid_at=None,
            )
        else:
            messages.error(request, "Cette transition de statut n'est pas autorisee.")
            return redirect("staff_payout_console")
        payout.save()
    if action in ("approve", "send"):
        try:
            payout = initiate_notchpay_transfer(payout_id)
            if payout.status == SellerPayoutRequest.Status.PAID:
                messages.success(request, "Transfert Notch Pay termine et confirme.")
            else:
                messages.success(request, "Transfert envoye a Notch Pay. Le statut sera confirme par webhook ou verification API.")
        except NotchPayUnavailable as exc:
            messages.warning(request, f"Le resultat est incertain; la demande reste en verification et ne sera pas renvoyee automatiquement. Actualisez son statut. {exc}")
        except NotchPayRejected as exc:
            messages.error(request, str(exc))
    elif action == "refresh":
        try:
            payout = refresh_notchpay_transfer(payout_id)
            messages.success(request, f"Statut Notch Pay verifie : {payout.get_status_display()}.")
        except NotchPayUnavailable as exc:
            messages.warning(request, f"Notch Pay ne confirme pas encore le transfert. {exc}")
        except NotchPayRejected as exc:
            messages.error(request, str(exc))
    elif action == "reject":
        messages.success(request, "Demande refusee; les revenus ont ete liberes.")
    else:
        messages.success(request, "Demande placee en verification.")
    return redirect("staff_payout_console")


@csrf_exempt
@require_POST
def notchpay_transfer_webhook(request):
    signature = request.headers.get("x-notch-signature", "")
    if not verify_notchpay_transfer_webhook(request.body, signature):
        return HttpResponse("Signature de transfert invalide ou secret non configure.", status=403)
    try:
        event = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return HttpResponse("Payload invalide.", status=400)
    if not isinstance(event, dict):
        return HttpResponse("Payload invalide.", status=400)
    event_type = str(event.get("type", ""))
    if event_type not in {"transfer.created", "transfer.processing", "transfer.complete", "transfer.failed"}:
        return HttpResponse("Evenement ignore.", status=200)
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    reference = str(data.get("reference") or event.get("reference") or "")[:80]
    transfer_id = str(data.get("id") or "")[:100]
    if not reference and not transfer_id:
        return HttpResponse("Reference du transfert absente.", status=400)
    event_id = event.get("id") or event.get("event_id")
    idempotency_key = str(event_id)[:160] if event_id else hashlib.sha256(request.body).hexdigest()
    webhook, created = PaymentWebhookEvent.objects.get_or_create(
        provider="notchpay-transfer", idempotency_key=idempotency_key,
        defaults={"payload": event},
    )
    if not created and webhook.processing_status in (PaymentWebhookEvent.ProcessingStatus.PROCESSED, PaymentWebhookEvent.ProcessingStatus.IGNORED):
        return HttpResponse("Notification deja traitee.", status=200)
    payout_query = Q()
    if reference:
        payout_query |= Q(transfer_reference=reference)
    if transfer_id:
        payout_query |= Q(provider_transfer_id=transfer_id)
    payout = SellerPayoutRequest.objects.filter(payout_query).first()
    if not payout:
        webhook.processing_status = PaymentWebhookEvent.ProcessingStatus.IGNORED
        webhook.error = "Aucune demande de retrait ne correspond au transfert."
        webhook.processed_at = timezone.now()
        webhook.save(update_fields=("processing_status", "error", "processed_at"))
        return HttpResponse("Notification sans demande locale correspondante.", status=200)
    try:
        payout = refresh_notchpay_transfer(payout.pk)
    except NotchPayUnavailable as exc:
        webhook.processing_status = PaymentWebhookEvent.ProcessingStatus.FAILED
        webhook.error = str(exc)[:240]
        webhook.save(update_fields=("processing_status", "error"))
        return HttpResponse("Verification Notch Pay temporairement indisponible.", status=503)
    except (NotchPayRejected, PaymentVerificationError) as exc:
        webhook.processing_status = PaymentWebhookEvent.ProcessingStatus.FAILED
        webhook.error = str(exc)[:240]
        webhook.save(update_fields=("processing_status", "error"))
        return HttpResponse("Transfert non valide; verification requise.", status=503)
    webhook.processing_status = PaymentWebhookEvent.ProcessingStatus.PROCESSED
    webhook.error = ""
    webhook.processed_at = timezone.now()
    webhook.save(update_fields=("processing_status", "error", "processed_at"))
    return HttpResponse("Notification de transfert verifiee.", status=200)


@login_required
@require_POST
def staff_recalculate_commissions(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    now, updated = timezone.now(), 0
    with transaction.atomic():
        rows = CreatorEarning.objects.select_for_update().filter(status__in=(CreatorEarning.Status.POLICY_PENDING, CreatorEarning.Status.SELLER_REVIEW))
        for earning in rows:
            rule = resolve_creator_commission_rule(earning.creator, earning.offer_type, earning.created_at)
            if not rule:
                continue
            approved = SellerApplication.objects.filter(email__iexact=earning.creator.email, status=SellerApplication.Status.ACCEPTED).exists()
            earning.commission_rule, earning.commission_bps = rule, rule.commission_bps
            earning.commission_amount_xaf = earning.gross_amount_xaf * rule.commission_bps // 10000
            earning.net_amount_xaf = earning.gross_amount_xaf - earning.commission_amount_xaf
            earning.available_at = earning.created_at + timedelta(days=rule.settlement_days)
            earning.status = CreatorEarning.Status.SELLER_REVIEW if not approved else (CreatorEarning.Status.CLEARING if earning.available_at > now else CreatorEarning.Status.AVAILABLE)
            earning.hold_reason = "" if approved else "La validation du vendeur doit ?tre v?rifi?e."
            earning.save()
            updated += 1
    messages.success(request, f"{updated} revenu(s) recalcul?(s) avec les taux configur?s.")
    return redirect("staff_payout_console")


@login_required
def seller_products(request):
    if not _require_seller(request):
        return HttpResponseForbidden()
    products = DigitalProduct.objects.filter(creator=request.user).prefetch_related("status_history__changed_by").order_by("-updated_at")
    return render(request, "marketplace/seller_products.html", {"products": products})


@login_required
def seller_product_edit(request, product_id=None):
    if not _require_seller(request):
        return HttpResponseForbidden()
    product = get_object_or_404(DigitalProduct, pk=product_id, creator=request.user) if product_id else None
    if product and product.review_status in {DigitalProduct.ReviewStatus.SUSPENDED, DigitalProduct.ReviewStatus.ARCHIVED}:
        messages.error(request, "Cette offre est suspendue ou archivée. Contactez l'équipe pour demander sa réactivation.")
        return redirect("seller_products")
    if request.method == "POST":
        form = DigitalProductForm(request.POST, request.FILES, instance=product)
        action = request.POST.get("action", "draft")
        if form.is_valid():
            previous_status = product.review_status if product else None
            title_changed = product is None or slugify(product.title) != slugify(form.cleaned_data["title"])
            product = form.save(commit=False)
            product.creator = request.user
            product.is_external = False
            base_slug = slugify(product.title)[:185] or "offre"
            if title_changed:
                product.slug = base_slug
                if DigitalProduct.objects.filter(slug=product.slug).exclude(pk=product.pk).exists():
                    product.slug = f"{base_slug}-{uuid4().hex[:6]}"
            if action == "submit":
                product.review_status = DigitalProduct.ReviewStatus.SUBMITTED
                product.submitted_at = timezone.now()
                product.is_published = False
            else:
                product.review_status = DigitalProduct.ReviewStatus.DRAFT
                product.is_published = False
            product.save()
            if previous_status != product.review_status:
                DigitalProductStatusHistory.objects.create(
                    product=product,
                    status=product.review_status,
                    changed_by=request.user,
                    note="Offre soumise à l'équipe de validation." if action == "submit" else "Brouillon enregistré par le créateur.",
                )
            if action == "preview":
                return redirect("seller_product_preview", product_id=product.pk)
            if action == "submit":
                messages.success(request, "Votre offre a été soumise pour validation.")
                return redirect("seller_products")
            messages.success(request, "Votre brouillon a été enregistré.")
            return redirect("seller_product_edit", product_id=product.pk)
    else:
        form = DigitalProductForm(instance=product)
    return render(request, "marketplace/seller_product_form.html", {"form": form, "product": product})


@login_required
def seller_product_preview(request, product_id):
    if not _require_seller(request):
        return HttpResponseForbidden()
    product = get_object_or_404(DigitalProduct.objects.select_related("creator"), pk=product_id, creator=request.user)
    return render(request, "marketplace/product_detail.html", {"product": product, "preview_mode": True})


def seller_application(request):
    if request.method == "POST":
        form = SellerApplicationForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("seller_application_success")
    else:
        form = SellerApplicationForm()
    return render(request, "marketplace/seller_application.html", {"form": form})


def seller_application_success(request):
    return render(request, "marketplace/seller_application_success.html")


def course_detail(request, slug):
    course = get_object_or_404(Course, slug=slug, is_published=True)
    enrollment = None
    next_lesson = None
    if request.user.is_authenticated:
        enrollment = Enrollment.objects.filter(user=request.user, course=course).first()
        if enrollment:
            lessons = Lesson.objects.filter(module__course=course).order_by("module__position", "position", "id")
            completed_ids = set(LessonProgress.objects.filter(enrollment=enrollment, is_completed=True).values_list("lesson_id", flat=True))
            next_lesson = next((item for item in lessons if item.id not in completed_ids), None)
    missing_prerequisites = _missing_course_prerequisites(request.user, course)
    assessments = list(Assessment.objects.filter(course=course, is_published=True).prefetch_related("questions"))
    for assessment in assessments:
        assessment.latest_attempt = AssessmentAttempt.objects.filter(enrollment=enrollment, assessment=assessment).first() if enrollment else None
    return render(request, "courses/detail.html", {"course": course, "enrollment": enrollment, "next_lesson": next_lesson, "missing_prerequisites": missing_prerequisites, "assessments": assessments, "in_cart": f"course-{course.pk}" in request.session.get("marketplace_cart", [])})


def _missing_course_prerequisites(user, course):
    prerequisites = list(course.prerequisites.all())
    if not prerequisites:
        return []
    if not user.is_authenticated:
        return prerequisites
    completed_ids = set(Certificate.objects.filter(
        enrollment__user=user,
        enrollment__course__in=prerequisites,
    ).values_list("enrollment__course_id", flat=True))
    return [prerequisite for prerequisite in prerequisites if prerequisite.pk not in completed_ids]


@login_required
def instructor_dashboard(request):
    if request.user.role != User.Role.INSTRUCTOR:
        return HttpResponseForbidden()
    courses = Course.objects.filter(instructor=request.user).prefetch_related("modules__lessons", "assessments")
    enrollments = Enrollment.objects.filter(course__instructor=request.user).select_related("user", "course").annotate(
        total_lessons=Count("course__modules__lessons", distinct=True),
        completed_lessons=Count("lesson_progress", filter=Q(lesson_progress__is_completed=True), distinct=True),
    ).order_by("course__title", "user__last_name", "user__first_name")
    for enrollment in enrollments:
        enrollment.display_progress_percent = round(enrollment.completed_lessons * 100 / enrollment.total_lessons) if enrollment.total_lessons else 0
    submissions = ProjectSubmission.objects.filter(
        enrollment__course__instructor=request.user
    ).select_related("enrollment__user", "enrollment__course", "lesson").order_by("-submitted_at")[:10]
    products = DigitalProduct.objects.filter(creator=request.user).order_by("-updated_at")[:6]
    assessment_attempts = AssessmentAttempt.objects.filter(assessment__course__instructor=request.user).select_related("assessment__course", "enrollment__user").order_by("-submitted_at")[:12]
    return render(request, "studio/dashboard.html", {"courses": courses, "products": products, "submissions": submissions, "enrollments": enrollments, "assessment_attempts": assessment_attempts})


def _can_manage_course(request, course):
    return request.user.is_staff or (
        request.user.role == User.Role.INSTRUCTOR and course.instructor_id == request.user.id
    )


@login_required
def studio_course_form(request, course_id=None):
    if not request.user.is_staff and request.user.role != User.Role.INSTRUCTOR:
        return HttpResponseForbidden()
    if course_id:
        course = get_object_or_404(Course, pk=course_id)
        if not _can_manage_course(request, course):
            return HttpResponseForbidden()
    else:
        course = Course(instructor=None if request.user.is_staff else request.user)
    form_class = StaffCourseStudioForm if request.user.is_staff else CourseStudioForm
    if request.method == "POST":
        form = form_class(request.POST, instance=course)
        if form.is_valid():
            course = form.save(commit=False)
            if not request.user.is_staff:
                course.instructor = request.user
                course.instructor_name = request.user.get_full_name() or request.user.username
            if not course.slug:
                base_slug = slugify(course.title)[:185] or "formation"
                course.slug = base_slug
                if Course.objects.filter(slug=course.slug).exclude(pk=course.pk).exists():
                    course.slug = f"{base_slug}-{uuid4().hex[:6]}"
            course.save()
            form.save_m2m()
            messages.success(request, "La formation a été enregistrée.")
            return redirect("studio_course_content", course_id=course.pk)
    else:
        form = form_class(instance=course)
    return render(request, "studio/course_form.html", {"form": form, "course": course, "staff_mode": request.user.is_staff})


@login_required
def studio_course_content(request, course_id):
    course = get_object_or_404(Course, pk=course_id)
    if not _can_manage_course(request, course):
        return HttpResponseForbidden()
    modules = course.modules.prefetch_related("lessons__resources")
    assessments = course.assessments.prefetch_related("questions", "module")
    return render(request, "studio/course_content.html", {"course": course, "modules": modules, "assessments": assessments, "staff_mode": request.user.is_staff})


@login_required
def studio_module_form(request, course_id, module_id=None):
    course = get_object_or_404(Course, pk=course_id)
    if not _can_manage_course(request, course):
        return HttpResponseForbidden()
    module = get_object_or_404(CourseModule, pk=module_id, course=course) if module_id else None
    if request.method == "POST":
        form = CourseModuleStudioForm(request.POST, instance=module)
        if form.is_valid():
            module = form.save(commit=False)
            module.course = course
            module.save()
            messages.success(request, "Le module a été enregistré.")
            return redirect("studio_course_content", course_id=course.pk)
    else:
        form = CourseModuleStudioForm(instance=module)
        if module is None:
            form.fields["position"].initial = course.modules.count() + 1
    return render(request, "studio/model_form.html", {"form": form, "title": "Modifier le module" if module else "Ajouter un module", "back_url": reverse("studio_course_content", kwargs={"course_id": course.pk}), "staff_mode": request.user.is_staff})


@login_required
def studio_lesson_form(request, course_id, module_id, lesson_id=None):
    course = get_object_or_404(Course, pk=course_id)
    if not _can_manage_course(request, course):
        return HttpResponseForbidden()
    module = get_object_or_404(CourseModule, pk=module_id, course=course)
    lesson = get_object_or_404(Lesson, pk=lesson_id, module=module) if lesson_id else None
    if request.method == "POST":
        form = LessonStudioForm(request.POST, instance=lesson)
        if form.is_valid():
            lesson = form.save(commit=False)
            lesson.module = module
            lesson.save()
            messages.success(request, "La leçon a été enregistrée.")
            return redirect("studio_course_content", course_id=course.pk)
    else:
        form = LessonStudioForm(instance=lesson)
        if lesson is None:
            form.fields["position"].initial = module.lessons.count() + 1
    return render(request, "studio/model_form.html", {"form": form, "title": "Modifier la leçon" if lesson else "Ajouter une leçon", "subtitle": module.title, "back_url": reverse("studio_course_content", kwargs={"course_id": course.pk}), "staff_mode": request.user.is_staff})


@login_required
def studio_resource_form(request, course_id, lesson_id, resource_id=None):
    course = get_object_or_404(Course, pk=course_id)
    if not _can_manage_course(request, course):
        return HttpResponseForbidden()
    lesson = get_object_or_404(Lesson, pk=lesson_id, module__course=course)
    resource = get_object_or_404(LessonResource, pk=resource_id, lesson=lesson) if resource_id else None
    if request.method == "POST":
        form = LessonResourceStudioForm(request.POST, request.FILES, instance=resource)
        if form.is_valid():
            resource = form.save(commit=False)
            resource.lesson = lesson
            resource.save()
            messages.success(request, "La ressource a été enregistrée.")
            return redirect("studio_course_content", course_id=course.pk)
    else:
        form = LessonResourceStudioForm(instance=resource)
        if resource is None:
            form.fields["position"].initial = lesson.resources.count() + 1
    return render(request, "studio/model_form.html", {"form": form, "title": "Modifier la ressource" if resource else "Ajouter une ressource", "subtitle": lesson.title, "back_url": reverse("studio_course_content", kwargs={"course_id": course.pk}), "multipart": True, "staff_mode": request.user.is_staff})


@login_required
def studio_assessment_form(request, course_id, assessment_id=None):
    course = get_object_or_404(Course, pk=course_id)
    if not _can_manage_course(request, course):
        return HttpResponseForbidden()
    assessment = get_object_or_404(Assessment, pk=assessment_id, course=course) if assessment_id else Assessment(course=course)
    if request.method == "POST":
        form = AssessmentStudioForm(request.POST, instance=assessment, course=course)
        question_formset = AssessmentQuestionFormSet(request.POST, instance=assessment, prefix="questions")
        if form.is_valid() and question_formset.is_valid():
            assessment = form.save(commit=False)
            assessment.course = course
            assessment.save()
            question_formset.instance = assessment
            question_formset.save()
            messages.success(request, "L'évaluation et ses questions ont été enregistrées.")
            return redirect("studio_course_content", course_id=course.pk)
    else:
        form = AssessmentStudioForm(instance=assessment, course=course)
        if assessment.pk is None:
            form.fields["position"].initial = course.assessments.count() + 1
        question_formset = AssessmentQuestionFormSet(instance=assessment, prefix="questions")
    return render(request, "studio/assessment_form.html", {"form": form, "question_formset": question_formset, "course": course, "assessment": assessment, "staff_mode": request.user.is_staff})


@login_required
def studio_submission_review(request, submission_id):
    submission = get_object_or_404(ProjectSubmission.objects.select_related("enrollment__course", "enrollment__user", "lesson"), pk=submission_id)
    if not _can_manage_course(request, submission.enrollment.course):
        return HttpResponseForbidden()
    if request.method == "POST":
        form = ProjectReviewForm(request.POST, instance=submission)
        if form.is_valid():
            form.save()
            messages.success(request, "Le retour a été enregistré.")
            return redirect("instructor_dashboard" if not request.user.is_staff else "staff_console")
    else:
        form = ProjectReviewForm(instance=submission)
    return render(request, "studio/submission_review.html", {"form": form, "submission": submission, "staff_mode": request.user.is_staff})


@login_required
def staff_console(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    return render(request, "studio/admin_dashboard.html", {
        "user_count": User.objects.count(),
        "creator_count": User.objects.filter(role=User.Role.INSTRUCTOR).count(),
        "course_count": Course.objects.count(),
        "published_course_count": Course.objects.filter(is_published=True).count(),
        "product_count": DigitalProduct.objects.count(),
        "pending_products": DigitalProduct.objects.filter(review_status__in=(DigitalProduct.ReviewStatus.SUBMITTED, DigitalProduct.ReviewStatus.UNDER_REVIEW)).select_related("creator").order_by("submitted_at")[:8],
        "application_count": SellerApplication.objects.filter(status__in=(SellerApplication.Status.NEW, SellerApplication.Status.REVIEWING)).count(),
        "enrollment_count": Enrollment.objects.count(),
        "submission_count": ProjectSubmission.objects.filter(status=ProjectSubmission.Status.SUBMITTED).count(),
        "event_count": Event.objects.count(),
        "order_count": Order.objects.count(),
        "pending_order_count": Order.objects.filter(status=Order.Status.PENDING_PAYMENT).count(),
    })


@login_required
def staff_course_list(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    courses = Course.objects.select_related("instructor").order_by("-updated_at")
    return render(request, "studio/admin_courses.html", {"courses": courses})


@login_required
def staff_product_list(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    products = DigitalProduct.objects.select_related("creator").order_by("review_status", "-submitted_at", "-updated_at")
    return render(request, "studio/admin_products.html", {"products": products})


@login_required
def staff_product_review(request, product_id):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    product = get_object_or_404(DigitalProduct.objects.select_related("creator"), pk=product_id)
    if request.method == "POST":
        form = DigitalProductReviewForm(request.POST, instance=product)
        if form.is_valid():
            previous_status = product.review_status
            note = form.cleaned_data.get("review_note", "").strip()
            product = form.save(commit=False)
            product.is_published = product.review_status == DigitalProduct.ReviewStatus.PUBLISHED
            product.save()
            if previous_status != product.review_status:
                DigitalProductStatusHistory.objects.create(product=product, status=product.review_status, changed_by=request.user, note=note or "Statut actualisé par l'équipe.")
            messages.success(request, "Le statut de publication a été mis à jour.")
            return redirect("staff_product_review", product_id=product.pk)
    else:
        form = DigitalProductReviewForm(instance=product)
    history = product.status_history.select_related("changed_by")
    return render(request, "studio/admin_product_review.html", {"product": product, "form": form, "history": history})


@login_required
def event_detail(request, slug):
    event = get_object_or_404(Event, slug=slug, is_published=True)
    reservation = None
    if request.user.is_authenticated:
        reservation = EventReservation.objects.filter(event=event, user=request.user).prefetch_related("payment_transactions").first()
    occupied = event.reservations.filter(status__in=(EventReservation.Status.PENDING_PAYMENT, EventReservation.Status.CONFIRMED)).count()
    return render(request, "marketplace/event_detail.html", {
        "event": event, "reservation": reservation, "now": timezone.now(),
        "remaining_places": None if event.capacity is None else max(event.capacity - occupied, 0),
    })


@login_required
@require_POST
def reserve_event(request, slug):
    with transaction.atomic():
        event = get_object_or_404(Event.objects.select_for_update(), slug=slug, is_published=True)
        if event.starts_at <= timezone.now():
            messages.error(request, "Les réservations sont fermées pour cet événement.")
            return redirect("event_detail", slug=slug)
        reservation, created = EventReservation.objects.select_for_update().get_or_create(
            event=event, user=request.user, defaults={
                "status": EventReservation.Status.CONFIRMED if event.ticket_price == 0 else EventReservation.Status.PENDING_PAYMENT,
                "payment_status": EventReservation.PaymentStatus.NOT_REQUIRED if event.ticket_price == 0 else EventReservation.PaymentStatus.PENDING,
            }
        )
        if not created and reservation.status == EventReservation.Status.CANCELLED:
            occupied = event.reservations.filter(status__in=(EventReservation.Status.PENDING_PAYMENT, EventReservation.Status.CONFIRMED)).count()
            if event.capacity is not None and occupied >= event.capacity:
                messages.error(request, "Il n'y a malheureusement plus de places disponibles.")
                return redirect("event_detail", slug=slug)
            reservation.status = EventReservation.Status.CONFIRMED if event.ticket_price == 0 else EventReservation.Status.PENDING_PAYMENT
            reservation.payment_status = EventReservation.PaymentStatus.NOT_REQUIRED if event.ticket_price == 0 else EventReservation.PaymentStatus.PENDING
            reservation.checked_in_at = None
            reservation.save(update_fields=("status", "payment_status", "checked_in_at", "updated_at"))
        elif not created:
            messages.info(request, "Vous avez déjà une réservation pour cet événement.")
            return redirect("event_detail", slug=slug)
        occupied = event.reservations.filter(status__in=(EventReservation.Status.PENDING_PAYMENT, EventReservation.Status.CONFIRMED)).count()
        if created and event.capacity is not None and occupied > event.capacity:
            reservation.delete()
            messages.error(request, "Il n'y a malheureusement plus de places disponibles.")
            return redirect("event_detail", slug=slug)
    if event.ticket_price == 0:
        subject = f"Votre place est réservée : {event.title}"
        body = f"Bonjour {request.user.get_full_name() or request.user.username},\n\nVotre place est confirmée pour {event.title}.\nDate : {timezone.localtime(event.starts_at).strftime('%d/%m/%Y à %H:%M')}\nLieu : {event.venue or event.city or 'Les informations de participation suivront.'}\n\nZENOBEGLOBE ACADEMY"
        if request.user.email:
            send_mail(subject, body, None, [request.user.email], fail_silently=True)
        messages.success(request, "Votre place gratuite est réservée. Un e-mail de confirmation vous a été envoyé.")
    else:
        return _start_whatsapp_payment(request, reservation=reservation)
    return redirect("event_detail", slug=slug)


@login_required
@require_POST
def cancel_event_reservation(request, slug):
    reservation = get_object_or_404(EventReservation, event__slug=slug, event__is_published=True, user=request.user)
    if reservation.status != EventReservation.Status.CANCELLED and reservation.event.starts_at > timezone.now():
        reservation.status = EventReservation.Status.CANCELLED
        reservation.save(update_fields=("status", "updated_at"))
        reservation.payment_transactions.filter(status__in=(PaymentTransaction.Status.PENDING, PaymentTransaction.Status.PROCESSING)).update(status=PaymentTransaction.Status.CANCELLED, failure_reason="Réservation annulée", updated_at=timezone.now())
        messages.success(request, "Votre réservation a été annulée.")
    return redirect("event_detail", slug=slug)


@login_required
def staff_event_reservations(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    if not request.user.is_staff and (request.user.role != User.Role.INSTRUCTOR or event.creator_id != request.user.id):
        return HttpResponseForbidden()
    reservations = event.reservations.select_related("user").order_by("-created_at")
    return render(request, "studio/admin_event_reservations.html", {"event": event, "reservations": reservations})


@login_required
@require_POST
def staff_event_reservation_action(request, event_id, reservation_id):
    event = get_object_or_404(Event, pk=event_id)
    if not request.user.is_staff and (request.user.role != User.Role.INSTRUCTOR or event.creator_id != request.user.id):
        return HttpResponseForbidden()
    reservation = get_object_or_404(EventReservation, pk=reservation_id, event=event)
    action = request.POST.get("action")
    if action == "confirm_whatsapp":
        if not request.user.is_staff:
            return HttpResponseForbidden()
        try:
            changed = _confirm_whatsapp_payment(request, reservation=reservation)
            messages.success(request, "Paiement WhatsApp confirme; le billet est valide." if changed else "Cette reservation etait deja confirmee.")
        except PaymentVerificationError as exc:
            messages.error(request, str(exc))
    elif action == "checkin" and reservation.status == EventReservation.Status.CONFIRMED:
        reservation.checked_in_at = timezone.now() if not reservation.checked_in_at else None
        reservation.save(update_fields=("checked_in_at", "updated_at"))
        messages.success(request, "La présence a été mise à jour.")
    elif action == "cancel":
        reservation.status = EventReservation.Status.CANCELLED
        reservation.save(update_fields=("status", "updated_at"))
        reservation.payment_transactions.filter(status__in=(PaymentTransaction.Status.PENDING, PaymentTransaction.Status.PROCESSING)).update(status=PaymentTransaction.Status.CANCELLED, failure_reason="Réservation annulée", updated_at=timezone.now())
        messages.success(request, "La réservation a été annulée.")
    return redirect("staff_event_reservations", event_id=event.pk)


@login_required
@require_POST
def staff_event_notify_participants(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    if not request.user.is_staff and (request.user.role != User.Role.INSTRUCTOR or event.creator_id != request.user.id):
        return HttpResponseForbidden()
    subject = request.POST.get("subject", "").strip()[:180] or f"Informations pour {event.title}"
    message = request.POST.get("message", "").strip()
    if not message:
        messages.error(request, "Ajoutez un message avant de notifier les participants.")
    else:
        addresses = list(event.reservations.filter(status=EventReservation.Status.CONFIRMED).exclude(user__email="").values_list("user__email", flat=True).distinct())
        send_mail(subject, message, None, addresses, fail_silently=True)
        messages.success(request, f"Notification envoyée à {len(addresses)} participant(s).")
    return redirect("staff_event_reservations", event_id=event.pk)


@login_required
def creator_event_list(request):
    if request.user.role != User.Role.INSTRUCTOR:
        return HttpResponseForbidden()
    events = Event.objects.filter(creator=request.user).annotate(reservation_count=Count("reservations", filter=Q(reservations__status__in=(EventReservation.Status.PENDING_PAYMENT, EventReservation.Status.CONFIRMED)))).order_by("-starts_at")
    return render(request, "studio/creator_events.html", {"events": events})


@login_required
def creator_event_form(request, event_id=None):
    if request.user.role != User.Role.INSTRUCTOR:
        return HttpResponseForbidden()
    event = get_object_or_404(Event, pk=event_id, creator=request.user) if event_id else None
    if request.method == "POST":
        form = CreatorEventStudioForm(request.POST, instance=event)
        if form.is_valid():
            event = form.save(commit=False)
            event.creator = request.user
            event.is_published = False
            if not event.slug:
                base_slug = slugify(event.title)[:185] or "evenement"
                event.slug = base_slug if not Event.objects.filter(slug=base_slug).exists() else f"{base_slug}-{uuid4().hex[:6]}"
            event.save()
            messages.success(request, "Votre événement a été enregistré comme brouillon et transmis à l'équipe pour validation.")
            return redirect("creator_event_list")
    else:
        form = CreatorEventStudioForm(instance=event)
    return render(request, "studio/model_form.html", {"form": form, "title": "Modifier mon événement" if event else "Proposer un événement", "subtitle": "Après enregistrement, l'équipe ZENOBEGLOBE examine votre événement avant publication.", "back_url": reverse("creator_event_list"), "staff_mode": False})


def staff_event_list(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    events = Event.objects.annotate(reservation_count=Count("reservations", filter=Q(reservations__status__in=(EventReservation.Status.PENDING_PAYMENT, EventReservation.Status.CONFIRMED)))).order_by("-starts_at")
    return render(request, "studio/admin_events.html", {"events": events})


@login_required
def staff_event_form(request, event_id=None):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    event = get_object_or_404(Event, pk=event_id) if event_id else None
    if request.method == "POST":
        form = EventStudioForm(request.POST, instance=event)
        if form.is_valid():
            event = form.save(commit=False)
            if not event.slug:
                base_slug = slugify(event.title)[:185] or "evenement"
                event.slug = base_slug
                if Event.objects.filter(slug=event.slug).exclude(pk=event.pk).exists():
                    event.slug = f"{base_slug}-{uuid4().hex[:6]}"
            event.save()
            messages.success(request, "L'événement a été enregistré.")
            return redirect("staff_event_list")
    else:
        form = EventStudioForm(instance=event)
    return render(request, "studio/model_form.html", {"form": form, "title": "Modifier l'événement" if event else "Créer un événement", "back_url": reverse("staff_event_list"), "staff_mode": True})


@login_required
def staff_application_list(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    applications = SellerApplication.objects.order_by("status", "-submitted_at")
    return render(request, "studio/admin_applications.html", {"applications": applications, "application_statuses": SellerApplication.Status.choices})


@login_required
@require_POST
def staff_application_update(request, application_id):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    application = get_object_or_404(SellerApplication, pk=application_id)
    form = SellerApplicationReviewForm(request.POST, instance=application)
    if form.is_valid():
        application = form.save()
        if application.status == SellerApplication.Status.ACCEPTED:
            User.objects.filter(email__iexact=application.email).update(role=User.Role.INSTRUCTOR)
        messages.success(request, "La candidature vendeur a été mise à jour.")
    return redirect("staff_application_list")


@login_required
def staff_user_list(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    users = User.objects.order_by("-date_joined")
    paginator = Paginator(users, 40)
    page_obj = paginator.get_page(request.GET.get("page"))
    for member in page_obj.object_list:
        member.management_form = UserManagementForm(instance=member, auto_id=f"user_{member.pk}_%s")
    return render(request, "studio/admin_users.html", {"page_obj": page_obj})


@login_required
@require_POST
def staff_user_update(request, user_id):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    member = get_object_or_404(User, pk=user_id)
    if member.pk == request.user.pk:
        messages.error(request, "Modifiez votre compte administrateur depuis le profil utilisateur.")
        return redirect("staff_user_list")
    form = UserManagementForm(request.POST, instance=member)
    if form.is_valid():
        form.save()
        messages.success(request, f"Le compte de {member.get_full_name() or member.username} a été mis à jour.")
    return redirect("staff_user_list")


@login_required
def staff_enrollment_list(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    enrollments = Enrollment.objects.select_related("user", "course").order_by("-enrolled_at")[:300]
    return render(request, "studio/admin_enrollments.html", {"enrollments": enrollments})


@login_required
def staff_enrollment_create(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    if request.method == "POST":
        form = EnrollmentStudioForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "L'inscription a été créée.")
            return redirect("staff_enrollment_list")
    else:
        form = EnrollmentStudioForm()
    return render(request, "studio/model_form.html", {"form": form, "title": "Inscrire un apprenant", "back_url": reverse("staff_enrollment_list"), "staff_mode": True})


@login_required
def staff_submission_list(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    submissions = ProjectSubmission.objects.select_related("enrollment__user", "enrollment__course", "lesson").order_by("-submitted_at")[:300]
    return render(request, "studio/admin_submissions.html", {"submissions": submissions})


@login_required
def staff_assessment_attempt_list(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    attempts = AssessmentAttempt.objects.select_related("enrollment__user", "assessment__course").order_by("-submitted_at")[:300]
    return render(request, "studio/admin_assessments.html", {"attempts": attempts})


@login_required
def student_dashboard(request):
    enrollments = list(Enrollment.objects.filter(user=request.user).select_related("course", "certificate"))
    for enrollment in enrollments:
        lessons = Lesson.objects.filter(module__course=enrollment.course).order_by("module__position", "position", "id")
        completed_ids = set(LessonProgress.objects.filter(enrollment=enrollment, is_completed=True).values_list("lesson_id", flat=True))
        enrollment.next_lesson = next((lesson for lesson in lessons if lesson.id not in completed_ids), None)
    event_reservations = EventReservation.objects.filter(user=request.user).select_related("event").order_by("event__starts_at")
    return render(request, "learners/dashboard.html", {"enrollments": enrollments, "event_reservations": event_reservations})


@login_required
@require_POST
def enroll_in_course(request, slug):
    course = get_object_or_404(Course, slug=slug, is_published=True)
    missing_prerequisites = _missing_course_prerequisites(request.user, course)
    if missing_prerequisites:
        messages.error(request, "Terminez d'abord les formations prérequises pour vous inscrire.")
        return redirect("course_detail", slug=course.slug)
    if course.price_fcfa > 0:
        return redirect("course_detail", slug=course.slug)
    Enrollment.objects.get_or_create(user=request.user, course=course)
    return redirect("student_dashboard")


@login_required
def assessment_detail(request, slug, assessment_id):
    course = get_object_or_404(Course, slug=slug, is_published=True)
    enrollment = get_object_or_404(Enrollment, user=request.user, course=course)
    assessment = get_object_or_404(Assessment.objects.prefetch_related("questions"), pk=assessment_id, course=course, is_published=True)
    questions = list(assessment.questions.all())
    if not questions:
        messages.info(request, "Cette évaluation n'a pas encore de questions.")
        return redirect("course_detail", slug=course.slug)
    if request.method == "POST":
        form = AssessmentAttemptForm(request.POST, questions=questions)
        if form.is_valid():
            answers = {str(question.pk): form.cleaned_data[f"question_{question.pk}"] for question in questions}
            total_points = sum(question.points for question in questions)
            earned_points = sum(question.points for question in questions if answers[str(question.pk)] == question.correct_option)
            score = round(earned_points * 100 / total_points) if total_points else 0
            attempt = AssessmentAttempt.objects.create(
                enrollment=enrollment,
                assessment=assessment,
                answers=answers,
                score=score,
                passed=score >= assessment.passing_score,
            )
            if attempt.passed:
                messages.success(request, f"Évaluation réussie : {score} %. ")
            else:
                messages.info(request, f"Résultat : {score} %. Vous pouvez réessayer.")
            return redirect("assessment_detail", slug=course.slug, assessment_id=assessment.pk)
    else:
        form = AssessmentAttemptForm(questions=questions)
    latest_attempt = AssessmentAttempt.objects.filter(enrollment=enrollment, assessment=assessment).first()
    return render(request, "learners/assessment.html", {
        "course": course,
        "assessment": assessment,
        "questions": questions,
        "form": form,
        "latest_attempt": latest_attempt,
    })


def _can_access_course(user, course):
    return user.is_authenticated and (
        user.is_staff
        or user.is_superuser
        or (user.role == User.Role.INSTRUCTOR and course.instructor_id == user.id)
        or Enrollment.objects.filter(user=user, course=course).exists()
    )


def lesson_detail(request, slug, lesson_id):
    course = get_object_or_404(Course, slug=slug, is_published=True)
    lesson = get_object_or_404(Lesson.objects.select_related("module", "module__course"), pk=lesson_id, module__course=course)
    if not lesson.is_preview and not _can_access_course(request.user, course):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), reverse("accounts:login"))
        return redirect("course_detail", slug=course.slug)
    enrollment = Enrollment.objects.filter(user=request.user, course=course).first() if request.user.is_authenticated else None
    progress = LessonProgress.objects.filter(enrollment=enrollment, lesson=lesson).first() if enrollment else None
    completed_lesson_ids = set(LessonProgress.objects.filter(enrollment=enrollment, is_completed=True).values_list("lesson_id", flat=True)) if enrollment else set()
    lessons = list(Lesson.objects.filter(module__course=course).select_related("module").order_by("module__position", "position", "id"))
    lesson_index = lessons.index(lesson)
    previous_lesson = lessons[lesson_index - 1] if lesson_index else None
    next_lesson = lessons[lesson_index + 1] if lesson_index + 1 < len(lessons) else None
    submission = ProjectSubmission.objects.filter(enrollment=enrollment, lesson=lesson).first() if enrollment else None
    submission_form = ProjectSubmissionForm(instance=submission) if enrollment and lesson.content_type == Lesson.ContentType.PROJECT else None
    return render(request, "learners/lesson.html", {"course": course, "lesson": lesson, "enrollment": enrollment, "progress": progress, "modules": course.modules.prefetch_related("lessons"), "previous_lesson": previous_lesson, "next_lesson": next_lesson, "completed_lesson_ids": completed_lesson_ids, "submission": submission, "submission_form": submission_form})


@login_required
@require_POST
def submit_project(request, slug, lesson_id):
    course = get_object_or_404(Course, slug=slug, is_published=True)
    lesson = get_object_or_404(Lesson, pk=lesson_id, module__course=course, content_type=Lesson.ContentType.PROJECT)
    enrollment = get_object_or_404(Enrollment, user=request.user, course=course)
    submission, _created = ProjectSubmission.objects.get_or_create(enrollment=enrollment, lesson=lesson)
    form = ProjectSubmissionForm(request.POST, instance=submission)
    if form.is_valid():
        submission = form.save(commit=False)
        submission.enrollment = enrollment
        submission.lesson = lesson
        submission.status = ProjectSubmission.Status.SUBMITTED
        submission.save()
        messages.success(request, "Votre projet a bien ete envoye.")
    else:
        messages.error(request, "Verifiez le lien et la presentation de votre projet.")
    return redirect("lesson_detail", slug=course.slug, lesson_id=lesson.id)


@login_required
def certificate_detail(request, certificate_id):
    certificate = get_object_or_404(
        Certificate.objects.select_related("enrollment__user", "enrollment__course"),
        pk=certificate_id,
        enrollment__user=request.user,
    )
    return render(request, "learners/certificate.html", {"certificate": certificate})


@login_required
@require_POST
def mark_lesson_complete(request, slug, lesson_id):
    course = get_object_or_404(Course, slug=slug, is_published=True)
    lesson = get_object_or_404(Lesson, pk=lesson_id, module__course=course)
    enrollment = Enrollment.objects.filter(user=request.user, course=course).first()
    if not enrollment:
        return HttpResponseForbidden("Inscription à la formation requise.")
    progress, _created = LessonProgress.objects.get_or_create(enrollment=enrollment, lesson=lesson)
    if not progress.is_completed:
        progress.is_completed = True
        progress.completed_at = timezone.now()
        progress.save(update_fields=("is_completed", "completed_at"))
    total_lessons = Lesson.objects.filter(module__course=course).count()
    completed_lessons = LessonProgress.objects.filter(enrollment=enrollment, is_completed=True).count()
    if total_lessons and completed_lessons >= total_lessons:
        Certificate.objects.get_or_create(enrollment=enrollment)
    lessons = list(Lesson.objects.filter(module__course=course).order_by("module__position", "position", "id"))
    current_index = lessons.index(lesson)
    if current_index + 1 < len(lessons):
        return redirect("lesson_detail", slug=course.slug, lesson_id=lessons[current_index + 1].id)
    return redirect("student_dashboard")


def download_lesson_resource(request, resource_id):
    resource = get_object_or_404(LessonResource.objects.select_related("lesson__module__course"), pk=resource_id)
    course = resource.lesson.module.course
    if not resource.lesson.is_preview and not _can_access_course(request.user, course):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), reverse("accounts:login"))
        return HttpResponseForbidden("Inscription à la formation requise.")
    if resource.file:
        return FileResponse(resource.file.open("rb"), as_attachment=True, filename=Path(resource.file.name).name)
    if resource.external_url:
        return redirect(resource.external_url)
    raise Http404("Cette ressource n’a pas encore de fichier.")
