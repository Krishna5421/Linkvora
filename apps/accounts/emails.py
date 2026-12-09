"""Account emails (verification, welcome, security alerts, deletion)."""

import logging

from django.conf import settings
from django.core import signing
from django.urls import reverse
from django.utils import timezone

from apps.core.mailer import send_email
from apps.core.utils import client_ip

logger = logging.getLogger("linkvora")

VERIFY_SALT = "linkvora.email.verify"


def _absolute(request, path: str) -> str:
    if settings.CANONICAL_URL:
        return f"{settings.CANONICAL_URL}{path}"
    if request is not None:
        return request.build_absolute_uri(path)
    return path


def _human_time() -> str:
    return timezone.localtime(timezone.now()).strftime("%d %b %Y, %H:%M %Z")


def _device(request) -> str:
    if request is None:
        return ""
    agent = request.META.get("HTTP_USER_AGENT", "") or ""
    return agent[:160]


def build_verification_url(request, user) -> str:
    token = signing.dumps({"uid": user.pk, "email": user.email}, salt=VERIFY_SALT)
    return _absolute(request, reverse("accounts:verify_email", args=[token]))


def send_verification_email(request, user) -> bool:
    """Send the email verification link. Returns False when email is unconfigured."""
    url = build_verification_url(request, user)
    if not settings.EMAIL_CONFIGURED:
        logger.info("Email delivery not configured; verification link for %s: %s", user.pk, url)
        return False
    return send_email(
        "verify",
        user.email,
        subject="Verify your Linkvora email",
        context={
            "display_name": user.display_name,
            "email": user.email,
            "verify_url": url,
            "preheader": f"Confirm {user.email} to finish setting up your Linkvora account.",
        },
        reply_to=settings.EMAIL_REPLY_TO or None,
    )


def send_welcome_email(request, user) -> bool:
    if not settings.EMAIL_CONFIGURED:
        return False
    return send_email(
        "welcome",
        user.email,
        subject="Welcome to Linkvora",
        context={
            "display_name": user.display_name,
            "username": user.username,
            "links_url": _absolute(request, reverse("links:list")),
            "preheader": "Your Linkvora account is ready — start tracking links.",
        },
        reply_to=settings.EMAIL_REPLY_TO or None,
    )


def send_password_changed_email(request, user) -> bool:
    if not settings.EMAIL_CONFIGURED:
        return False
    return send_email(
        "password_changed",
        user.email,
        subject="Your Linkvora password was changed",
        context={
            "display_name": user.display_name,
            "changed_at": _human_time(),
            "ip": client_ip(request) or "",
            "device": _device(request),
            "security_url": _absolute(request, reverse("accounts:security")),
            "preheader": "Your password was just changed. Review your account security.",
        },
        reply_to=settings.EMAIL_REPLY_TO or None,
    )


def send_login_alert_email(request, user) -> bool:
    if not settings.EMAIL_CONFIGURED:
        return False
    return send_email(
        "login_alert",
        user.email,
        subject="New sign-in to your Linkvora account",
        context={
            "display_name": user.display_name,
            "signed_in_at": _human_time(),
            "ip": client_ip(request) or "",
            "device": _device(request),
            "security_url": _absolute(request, reverse("accounts:security")),
            "preheader": "A new sign-in to your Linkvora account was detected.",
        },
        reply_to=settings.EMAIL_REPLY_TO or None,
    )


def send_preferences_email(user, email_enabled: bool) -> bool:
    """Confirm an email-notification change; the last message when it is off."""
    if not settings.EMAIL_CONFIGURED:
        return False
    state = "on" if email_enabled else "off"
    return send_email(
        "notification_preferences",
        user.email,
        subject=f"Email notifications are now {state}",
        context={
            "display_name": user.display_name,
            "email": user.email,
            "state": state,
            "preferences_url": _absolute(None, reverse("accounts:preferences")),
            "preheader": f"Email notifications are now {state} for {user.email}.",
        },
        reply_to=settings.EMAIL_REPLY_TO or None,
    )


def send_account_deleted_email(email: str, display_name: str, username: str) -> bool:
    """Sent after the row is gone, so it deliberately takes the captured values."""
    if not email or not settings.EMAIL_CONFIGURED:
        return False
    return send_email(
        "account_deleted",
        email,
        subject="Your Linkvora account has been deleted",
        context={
            "display_name": display_name,
            "username": username,
            "deleted_at": _human_time(),
            "support_url": f"mailto:{settings.SUPPORT_EMAIL}",
            "preheader": f"The account @{username} and its data were permanently deleted.",
        },
        reply_to=settings.EMAIL_REPLY_TO or None,
    )
