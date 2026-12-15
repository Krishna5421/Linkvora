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


def send_otp_email(
    email: str,
    code: str,
    *,
    purpose: str,
    display_name: str = "",
    expires_minutes: int = 10,
) -> bool:
    """Send the 6-digit code. The code is never logged or put in a URL."""
    if not settings.EMAIL_CONFIGURED:
        return False
    is_change = purpose == "email_change"
    subject = (
        "Confirm your new Linkvora email" if is_change else "Verify your Linkvora email"
    )
    return send_email(
        "otp",
        email,
        subject=subject,
        context={
            "display_name": display_name or "there",
            "email": email,
            "code": code,
            "purpose": purpose,
            "is_change": is_change,
            "expires_minutes": expires_minutes,
            "preheader": f"Your Linkvora verification code is {code}. It expires in {expires_minutes} minutes.",
        },
        reply_to=settings.EMAIL_REPLY_TO or None,
    )


def send_email_change_request_email(request, user, new_email: str) -> bool:
    """Warn the current inbox that a change was requested. No code inside."""
    if not settings.EMAIL_CONFIGURED:
        return False
    return send_email(
        "email_change_request",
        user.email,
        subject="Email change requested for your Linkvora account",
        context={
            "display_name": user.display_name,
            "old_email": user.email,
            "new_email": new_email,
            "requested_at": _human_time(),
            "profile_url": _absolute(request, reverse("accounts:profile")),
            "preheader": f"A change to {new_email} was requested. Your current address stays active until it is verified.",
        },
        reply_to=settings.EMAIL_REPLY_TO or None,
    )


def send_email_change_confirmation_email(request, user) -> bool:
    """Confirm the new address after its OTP succeeded."""
    if not settings.EMAIL_CONFIGURED:
        return False
    return send_email(
        "email_change_confirmation",
        user.email,
        subject="Your Linkvora email address was updated",
        context={
            "display_name": user.display_name,
            "email": user.email,
            "changed_at": _human_time(),
            "profile_url": _absolute(request, reverse("accounts:profile")),
            "preheader": f"{user.email} is now the email address on your Linkvora account.",
        },
        reply_to=settings.EMAIL_REPLY_TO or None,
    )


def send_email_change_security_email(request, old_email: str, new_email: str, display_name: str) -> bool:
    """Security notice to the address that just stopped being primary."""
    if not settings.EMAIL_CONFIGURED:
        return False
    return send_email(
        "email_change_security",
        old_email,
        subject="The email address on your Linkvora account changed",
        context={
            "display_name": display_name or "there",
            "old_email": old_email,
            "new_email": new_email,
            "changed_at": _human_time(),
            "security_url": _absolute(request, reverse("accounts:security")),
            "preheader": f"Your account email changed from {old_email} to {new_email}.",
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
