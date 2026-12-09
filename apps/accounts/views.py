"""Authentication, profile, preferences and security views."""

import logging

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth import views as auth_views
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.guests import migrate_guest_links
from apps.core.mailer import send_email
from apps.core.ratelimit import check_rate_limit, rate_identity
from apps.core.utils import client_ip, log_audit, record_activity
from apps.notifications.helpers import notify

from .emails import (
    VERIFY_SALT,
    send_account_deleted_email,
    send_login_alert_email,
    send_password_changed_email,
    send_preferences_email,
    send_verification_email,
    send_welcome_email,
)
from .forms import DeleteAccountForm, LoginForm, PreferencesForm, ProfileForm, RegisterForm
from .models import User

logger = logging.getLogger("linkvora")


class StyledPasswordResetForm(PasswordResetForm):
    email = forms.EmailField(
        label="Email address",
        max_length=254,
        widget=forms.EmailInput(
            attrs={"class": "input", "autocomplete": "email", "placeholder": "you@example.com"}
        ),
    )

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email, html_email_template_name=None):
        """Route the reset message through Linkvora's mailer (Brevo/SMTP aware)."""
        protocol = context.get("protocol", "https")
        domain = context.get("domain", "")
        path = reverse("accounts:password_reset_confirm", kwargs={"uidb64": context["uid"], "token": context["token"]})
        base = settings.CANONICAL_URL or f"{protocol}://{domain}"
        send_email(
            "password_reset",
            to_email,
            subject="Reset your Linkvora password",
            context={
                "display_name": context["user"].display_name,
                "email": context["user"].email,
                "reset_url": f"{base}{path}",
                "preheader": "Choose a new password for your Linkvora account.",
            },
            reply_to=settings.EMAIL_REPLY_TO or None,
        )


# Django's reset view; StyledPasswordResetForm routes mail through the mailer.
PasswordResetGateView = auth_views.PasswordResetView


class StyledSetPasswordForm(SetPasswordForm):
    new_password1 = forms.CharField(
        label="New password",
        widget=forms.PasswordInput(attrs={"class": "input", "autocomplete": "new-password"}),
        strip=False,
        help_text="At least 8 characters, not entirely numeric.",
    )
    new_password2 = forms.CharField(
        label="Confirm new password",
        widget=forms.PasswordInput(attrs={"class": "input", "autocomplete": "new-password"}),
        strip=False,
    )


def _safe_next(request, fallback="/dashboard/"):
    candidate = request.POST.get("next") or request.GET.get("next") or ""
    if candidate and url_has_allowed_host_and_scheme(
        candidate, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return candidate
    return fallback


@ensure_csrf_cookie
def register(request):
    if request.user.is_authenticated:
        return redirect("/dashboard/")

    form = RegisterForm(request.POST or None)
    if request.method == "POST":
        limit = check_rate_limit("register", f"ip:{client_ip(request)}", 10)
        if not limit.allowed:
            form.add_error(None, "Too many sign-up attempts. Please wait a little and try again.")
        elif form.is_valid():
            with transaction.atomic():
                user = form.save()
            migrated = migrate_guest_links(request, user)
            auth_login(request, user)
            _remember_session(request)
            request.session["lv_ip"] = client_ip(request)
            request.session["lv_agent"] = request.META.get("HTTP_USER_AGENT", "")[:200]
            notify(
                user,
                "security",
                "Welcome to Linkvora",
                "Your account is ready. Create your first tracked link to see analytics in action.",
                "/links/new/",
            )
            log_audit(user, "user.registered", user, f"@{user.username}", request)
            if settings.EMAIL_CONFIGURED:
                send_welcome_email(request, user)
                send_verification_email(request, user)
            message = "Welcome to Linkvora! Your account is ready."
            if migrated:
                message += f" We imported {migrated} link{'s' if migrated != 1 else ''} from this browser."
            messages.success(request, message)
            return redirect("/dashboard/?welcome=1")

    return render(
        request,
        "accounts/register.html",
        {"form": form, "page_title": "Create your Linkvora account", "body_class": "page-auth"},
    )


def _remember_session(request):
    if request.POST.get("remember"):
        request.session.set_expiry(60 * 60 * 24 * 30)
    else:
        request.session.set_expiry(0)


@ensure_csrf_cookie
def login_view(request):
    if request.user.is_authenticated:
        return redirect(_safe_next(request))

    form = LoginForm(request.POST or None)
    if request.method == "POST":
        identifier = (request.POST.get("identifier") or "").strip()
        limit = check_rate_limit(
            "login", f"{client_ip(request)}:{identifier.lower()}", settings.RATE_LIMITS["login"]
        )
        if not limit.allowed:
            form.add_error(None, "Too many sign-in attempts. Please wait a few minutes and try again.")
        elif form.is_valid():
            identifier = form.cleaned_data["identifier"].strip()
            password = form.cleaned_data["password"]
            # One query resolves either identifier instead of two round-trips.
            account = (
                User.objects.filter(
                    Q(email__iexact=identifier) | Q(username__iexact=identifier)
                )
                .order_by("pk")
                .first()
            )
            user = authenticate(
                request,
                username=account.username if account else identifier,
                password=password,
            )
            if user is None:
                form.add_error(None, "Those details don't match an account. Please try again.")
            elif not user.is_active:
                form.add_error(
                    None,
                    "This account has been deactivated. Contact support if you believe this is a mistake.",
                )
            else:
                current_ip = client_ip(request)
                previous_ip = user.last_login_ip
                auth_login(request, user)
                _remember_session(request)
                request.session["lv_ip"] = current_ip
                request.session["lv_agent"] = request.META.get("HTTP_USER_AGENT", "")[:200]
                user.touch_last_seen()
                log_audit(user, "user.login", user, "", request)
                # Security alert only when the account is known to sign in elsewhere.
                if previous_ip and current_ip and previous_ip != current_ip:
                    notify(
                        user,
                        "security",
                        "New sign-in detected",
                        f"A sign-in from a new location ({current_ip}) was recorded for your account.",
                        "/settings/security/",
                    )
                    send_login_alert_email(request, user)
                if previous_ip != current_ip:
                    User.objects.filter(pk=user.pk).update(last_login_ip=current_ip)
                return redirect(_safe_next(request))

    return render(
        request,
        "accounts/login.html",
        {"form": form, "page_title": "Sign in to Linkvora", "body_class": "page-auth"},
    )


@require_POST
def logout_view(request):
    if request.user.is_authenticated:
        log_audit(request.user, "user.logout", request.user, "", request)
    auth_logout(request)
    messages.info(request, "You've been signed out.")
    return redirect("/")


@login_required
def verify_email(request, token):
    try:
        payload = signing.loads(token, salt=VERIFY_SALT, max_age=60 * 60 * 24 * 3)
    except signing.SignatureExpired:
        messages.error(request, "That verification link has expired. Request a new one below.")
        return redirect("/settings/security/")
    except signing.BadSignature:
        messages.error(request, "That verification link isn't valid.")
        return redirect("/settings/security/")

    if str(payload.get("uid")) != str(request.user.pk):
        messages.error(request, "That verification link belongs to a different account.")
        return redirect("/settings/security/")

    request.user.email_verified = True
    request.user.email_verified_at = timezone.now()
    request.user.save(update_fields=["email_verified", "email_verified_at"])
    messages.success(request, "Email verified. Your account is fully set up.")
    return redirect("/settings/profile/")


@login_required
@require_POST
def resend_verification(request):
    if request.user.email_verified:
        messages.info(request, "Your email is already verified.")
    elif send_verification_email(request, request.user):
        messages.success(request, "Verification email sent. Check your inbox.")
    else:
        messages.warning(
            request,
            "Email delivery isn't configured on this deployment, so verification emails can't be sent right now.",
        )
    return redirect("/settings/security/")


@login_required
@ensure_csrf_cookie
def profile(request):
    from apps.biopages.models import BioPage

    previous_email = request.user.email
    form = ProfileForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        BioPage.objects.update_or_create(
            owner=user,
            defaults={
                "title": user.display_name,
                "bio": form.cleaned_data.get("bio", "").strip(),
            },
        )
        record_activity(user, "security", "Profile updated", "Your account details were updated.", "/settings/profile/")
        messages.success(request, "Profile saved.")
        if user.email != previous_email and settings.EMAIL_CONFIGURED:
            send_verification_email(request, user)
            messages.info(request, "We sent a verification link to your new email address.")
        return redirect("/settings/profile/")

    return render(
        request,
        "settings/profile.html",
        {"form": form, "page_title": "Profile — Linkvora", "settings_section": "profile"},
    )


@login_required
@ensure_csrf_cookie
def preferences(request):
    from apps.notifications.models import NotificationPreference

    prefs, _ = NotificationPreference.objects.get_or_create(user=request.user)
    previous_email_enabled = prefs.email_enabled
    form = PreferencesForm(
        request.POST or None,
        initial={
            "theme_preference": request.user.theme_preference,
            "animations_enabled": request.user.animations_enabled,
            "email_notifications": prefs.email_enabled,
            "inapp_enabled": prefs.inapp_enabled,
            "click_alerts": prefs.click_alerts,
            "expiry_alerts": prefs.expiry_alerts,
            "campaign_alerts": prefs.campaign_alerts,
        },
    )
    if request.method == "POST" and form.is_valid():
        request.user.theme_preference = form.cleaned_data["theme_preference"]
        request.user.animations_enabled = form.cleaned_data["animations_enabled"]
        request.user.save(update_fields=["theme_preference", "animations_enabled"])
        prefs.email_enabled = form.cleaned_data["email_notifications"]
        prefs.inapp_enabled = form.cleaned_data["inapp_enabled"]
        prefs.click_alerts = form.cleaned_data["click_alerts"]
        prefs.expiry_alerts = form.cleaned_data["expiry_alerts"]
        prefs.campaign_alerts = form.cleaned_data["campaign_alerts"]
        prefs.save(
            update_fields=[
                "email_enabled",
                "inapp_enabled",
                "click_alerts",
                "expiry_alerts",
                "campaign_alerts",
                "updated_at",
            ]
        )
        if previous_email_enabled != prefs.email_enabled:
            send_preferences_email(request.user, prefs.email_enabled)
        messages.success(request, "Preferences saved.")
        return redirect("/settings/preferences/")

    return render(
        request,
        "settings/preferences.html",
        {
            "form": form,
            "page_title": "Preferences — Linkvora",
            "settings_section": "preferences",
            "email_configured": settings.EMAIL_CONFIGURED,
        },
    )


def _active_sessions(request):
    """List this user's server-side sessions (current one flagged)."""
    sessions = []
    try:
        rows = Session.objects.filter(expire_date__gt=timezone.now()).order_by("-expire_date")[:200]
        for row in rows:
            try:
                data = row.get_decoded()
            except Exception:
                continue
            if str(data.get("_auth_user_id")) != str(request.user.pk):
                continue
            sessions.append(
                {
                    "key": row.session_key,
                    "expire_date": row.expire_date,
                    "ip": data.get("lv_ip", "Unknown"),
                    "agent": data.get("lv_agent", ""),
                    "current": row.session_key == request.session.session_key,
                }
            )
    except Exception:  # pragma: no cover - sessions table may be unavailable
        logger.exception("Unable to list sessions")
    return sessions


@login_required
@ensure_csrf_cookie
def security(request):
    password_form = PasswordChangeForm(request.user)
    for field in password_form.fields.values():
        field.widget.attrs.setdefault("class", "input")
    return render(
        request,
        "settings/security.html",
        {
            "password_form": password_form,
            "delete_form": DeleteAccountForm(user=request.user),
            "sessions": _active_sessions(request),
            "page_title": "Security — Linkvora",
            "settings_section": "security",
        },
    )


@login_required
@require_POST
def change_password(request):
    form = PasswordChangeForm(request.user, request.POST)
    if form.is_valid():
        form.save()
        update_session_auth_hash(request, form.user)
        notify(
            request.user,
            "security",
            "Password changed",
            "Your Linkvora password was updated from this device.",
            "/settings/security/",
        )
        log_audit(request.user, "user.password_changed", request.user, "", request)
        send_password_changed_email(request, request.user)
        messages.success(request, "Password updated successfully.")
    else:
        first_error = next((msg for errors in form.errors.values() for msg in errors), None)
        messages.error(request, first_error or "We couldn't update your password.")
    return redirect("/settings/security/")


@login_required
@require_POST
def terminate_session(request, session_key):
    if session_key == request.session.session_key:
        messages.error(request, "That's your current session. Use “Sign out” to end it.")
        return redirect("/settings/security/")
    deleted = False
    try:
        row = Session.objects.filter(session_key=session_key).first()
        if row:
            data = row.get_decoded()
            if str(data.get("_auth_user_id")) == str(request.user.pk):
                row.delete()
                deleted = True
    except Exception:
        logger.exception("Unable to terminate session")
    if deleted:
        log_audit(request.user, "user.session_terminated", request.user, session_key[:12], request)
        messages.success(request, "Session signed out.")
    else:
        messages.error(request, "That session could not be found.")
    return redirect("/settings/security/")


@login_required
@require_POST
def delete_account(request):
    form = DeleteAccountForm(request.POST, user=request.user)
    if not form.is_valid():
        message = next(
            (msg for errors in form.errors.values() for msg in errors),
            "Please confirm your password to delete your account.",
        )
        messages.error(request, message)
        return redirect("/settings/security/")

    user = request.user
    username = user.username
    email = user.email
    display_name = user.display_name
    with transaction.atomic():
        user.delete()
    auth_logout(request)
    send_account_deleted_email(email, display_name, username)
    logger.info("Account deleted: %s", username)
    return render(
        request,
        "accounts/deleted.html",
        {"page_title": "Account deleted — Linkvora", "body_class": "page-auth"},
    )


# ---------------------------------------------------------------------------
# JSON endpoints
# ---------------------------------------------------------------------------
class PreferencesAPI(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        theme = request.data.get("theme")
        animations = request.data.get("animations")
        updated = {}

        if theme is not None:
            if theme not in dict(User.Theme.choices):
                return Response(
                    {
                        "success": False,
                        "message": "That theme isn't available.",
                        "errors": {"theme": ["Choose dark, light or system."]},
                    },
                    status=400,
                )
            request.user.theme_preference = theme
            updated["theme"] = theme

        if animations is not None:
            request.user.animations_enabled = bool(animations)
            updated["animations"] = request.user.animations_enabled

        if updated:
            request.user.save()

        return Response({"success": True, "data": updated})


class UsernameAvailabilityAPI(APIView):
    def get(self, request):
        from .constants import RESERVED_USERNAMES

        username = (request.query_params.get("username") or "").strip()
        if not username:
            return Response(
                {"success": False, "message": "Enter a username.", "errors": {"username": ["Required."]}},
                status=400,
            )
        limit = check_rate_limit("username_check", f"ip:{client_ip(request)}", 60)
        if not limit.allowed:
            return Response(
                {"success": False, "message": "Too many checks. Please slow down.", "errors": {}},
                status=429,
            )

        import re

        if not re.match(r"^[A-Za-z0-9_]{3,30}$", username):
            return Response(
                {
                    "success": True,
                    "data": {"available": False, "message": "Use 3–30 letters, numbers or underscores."},
                }
            )
        if username.lower() in RESERVED_USERNAMES:
            return Response(
                {"success": True, "data": {"available": False, "message": "That username is reserved."}}
            )
        taken = User.objects.filter(username__iexact=username).exists()
        return Response(
            {
                "success": True,
                "data": {
                    "available": not taken,
                    "message": "That username is taken." if taken else "That username is available.",
                },
            }
        )
