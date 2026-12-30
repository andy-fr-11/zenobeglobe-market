from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import PasswordChangeDoneView, PasswordChangeView, PasswordResetCompleteView, PasswordResetConfirmView, PasswordResetDoneView, PasswordResetView
from django.contrib.sessions.models import Session
from django.core import signing
from django.core.mail import send_mail
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import LearnerSignUpForm, ProfileForm, ResendVerificationForm
from .models import User


EMAIL_VERIFICATION_SALT = "accounts.email-verification"


def _send_verification_email(request, user, next_url=None):
    token = signing.dumps({"user_id": user.pk, "email": user.email, "next": next_url}, salt=EMAIL_VERIFICATION_SALT)
    verification_url = request.build_absolute_uri(
        reverse("accounts:verify_email", kwargs={"token": token})
    )
    body = render_to_string("accounts/emails/verify_email.txt", {"user": user, "verification_url": verification_url})
    send_mail(
        "Confirmez votre adresse e-mail — ZENOBEGLOBE",
        body,
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=False,
    )


def _safe_next_url(request):
    target = request.POST.get("next") or request.GET.get("next")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return None


def signup(request):
    next_url = _safe_next_url(request)
    if request.user.is_authenticated:
        return redirect(next_url or "home")
    form = LearnerSignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        if settings.REQUIRE_EMAIL_VERIFICATION:
            _send_verification_email(request, user, next_url=next_url)
            return render(request, "accounts/verification_sent.html", {"email": user.email})
        user.email_verified = True
        user.is_active = True
        user.save(update_fields=("email_verified", "is_active"))
        login(request, user)
        return redirect(next_url or "home")
    return render(request, "accounts/signup.html", {"form": form, "next_url": next_url})


def user_login(request):
    next_url = _safe_next_url(request)
    if request.user.is_authenticated:
        return redirect(next_url or "home")
    form_data = request.POST.copy() if request.method == "POST" else None
    if form_data is not None:
        identifier = (form_data.get("username") or "").strip()
        if "@" in identifier:
            account = User.objects.filter(email__iexact=identifier).only("username").first()
        else:
            account = User.objects.filter(username__iexact=identifier).only("username").first()
        if account:
            form_data["username"] = account.username
    form = AuthenticationForm(request, data=form_data)
    form.fields["username"].label = "Nom d'utilisateur ou adresse e-mail"
    form.fields["password"].label = "Mot de passe"
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect(_safe_next_url(request) or "home")
    return render(request, "accounts/login.html", {"form": form, "next_url": next_url})


def verify_email(request, token):
    try:
        payload = signing.loads(
            token,
            salt=EMAIL_VERIFICATION_SALT,
            max_age=settings.EMAIL_VERIFICATION_TIMEOUT_SECONDS,
        )
    except signing.SignatureExpired:
        return render(request, "accounts/verification_invalid.html", {"expired": True})
    except signing.BadSignature:
        return render(request, "accounts/verification_invalid.html", {"expired": False})
    user = get_object_or_404(User, pk=payload.get("user_id"), email=payload.get("email"))
    if not user.email_verified or not user.is_active:
        user.email_verified = True
        user.is_active = True
        user.save(update_fields=("email_verified", "is_active"))
    next_url = payload.get("next")
    if not next_url or not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        next_url = None
    login_url = reverse("accounts:login")
    if next_url:
        login_url = f"{login_url}?{urlencode({'next': next_url})}"
    return render(request, "accounts/verification_success.html", {"user": user, "login_url": login_url})


def resend_verification(request):
    form = ResendVerificationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"].strip().lower()
        user = User.objects.filter(email__iexact=email, email_verified=False).first()
        if user:
            _send_verification_email(request, user)
        return render(request, "accounts/verification_resent.html")
    return render(request, "accounts/resend_verification.html", {"form": form})


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        email_changed = form.cleaned_data["email"] != request.user.email
        user = form.save(commit=False)
        if email_changed:
            user.email_verified = False
            user.is_active = False
        user.save()
        if email_changed:
            logout(request)
            _send_verification_email(request, user)
            return render(request, "accounts/profile_email_verification.html", {"email": user.email})
        messages.success(request, "Votre profil a été mis à jour.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form})


@login_required
def user_sessions(request):
    active_sessions = []
    current_key = request.session.session_key
    for session in Session.objects.filter(expire_date__gt=timezone.now()):
        try:
            data = session.get_decoded()
        except (TypeError, ValueError):
            continue
        if data.get("_auth_user_id") == str(request.user.pk):
            active_sessions.append({"is_current": session.session_key == current_key, "expires_at": session.expire_date})
    if request.method == "POST" and request.POST.get("action") == "revoke_others":
        other_keys = [session.session_key for session in Session.objects.filter(expire_date__gt=timezone.now()) if session.session_key != current_key and session.get_decoded().get("_auth_user_id") == str(request.user.pk)]
        Session.objects.filter(session_key__in=other_keys).delete()
        messages.success(request, "Les autres sessions ont été déconnectées.")
        return redirect("accounts:sessions")
    return render(request, "accounts/sessions.html", {"active_sessions": active_sessions, "other_session_count": sum(not item["is_current"] for item in active_sessions)})


class AccountPasswordResetView(PasswordResetView):
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/emails/password_reset_email.txt"
    subject_template_name = "accounts/emails/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")


class AccountPasswordResetDoneView(PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class AccountPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")


class AccountPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"


class AccountPasswordChangeView(PasswordChangeView):
    template_name = "accounts/password_change_form.html"
    success_url = reverse_lazy("accounts:password_change_done")
    login_url = reverse_lazy("accounts:login")


class AccountPasswordChangeDoneView(PasswordChangeDoneView):
    template_name = "accounts/password_change_done.html"
    login_url = reverse_lazy("accounts:login")


@require_POST
def user_logout(request):
    logout(request)
    return redirect("home")
