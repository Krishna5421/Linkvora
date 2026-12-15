"""Email OTP rules — one place for generation, expiry, attempts and cooldown."""

from __future__ import annotations

import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone

from .models import EmailOTP

OTP_LENGTH = 6
OTP_TTL_SECONDS = 10 * 60
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN = 60
OTP_RESEND_HOURLY_LIMIT = 6

REGISTER = EmailOTP.PURPOSE_REGISTER
EMAIL_CHANGE = EmailOTP.PURPOSE_EMAIL_CHANGE

# Verify results. The view turns these into user-facing messages.
OK = "ok"
MISSING = "missing"
EXPIRED = "expired"
LOCKED = "locked"
MISMATCH = "mismatch"


def generate_code() -> str:
    """Cryptographically secure 6-digit code, zero padded."""
    return f"{secrets.randbelow(10**OTP_LENGTH):0{OTP_LENGTH}d}"


def mask_email(email: str) -> str:
    """``krishna@example.com`` → ``kr***@example.com`` for display."""
    email = (email or "").strip()
    if "@" not in email:
        return "your email address"
    local, domain = email.split("@", 1)
    keep = local[:2] if len(local) > 2 else local[:1]
    return f"{keep}***@{domain}"


def latest_otp(user, purpose: str) -> EmailOTP | None:
    return (
        EmailOTP.objects.filter(
            user=user, purpose=purpose, consumed_at__isnull=True
        )
        .order_by("-created_at")
        .first()
    )


def issue_otp(user, purpose: str, email: str) -> tuple[EmailOTP, str]:
    """Invalidate older codes for this purpose, then store a new hashed code."""
    code = generate_code()
    now = timezone.now()
    with transaction.atomic():
        EmailOTP.objects.filter(
            user=user, purpose=purpose, consumed_at__isnull=True
        ).update(consumed_at=now)
        record = EmailOTP.objects.create(
            user=user,
            purpose=purpose,
            email=email.strip().lower(),
            code_hash=make_password(code),
            expires_at=now + timedelta(seconds=OTP_TTL_SECONDS),
        )
    return record, code


def resend_wait_seconds(user, purpose: str) -> int:
    """Seconds left before another code may be requested. 0 means allowed."""
    record = latest_otp(user, purpose)
    if record is None:
        return 0
    elapsed = (timezone.now() - record.created_at).total_seconds()
    return max(0, int(OTP_RESEND_COOLDOWN - elapsed))


def active_seconds_remaining(user, purpose: str) -> int:
    record = latest_otp(user, purpose)
    if record is None or record.is_expired:
        return 0
    return max(0, int((record.expires_at - timezone.now()).total_seconds()))


def verify_otp(user, purpose: str, email: str, code: str) -> tuple[str, EmailOTP | None]:
    """Check a code on the server. Increments attempts and consumes on success."""
    now = timezone.now()
    with transaction.atomic():
        record = (
            EmailOTP.objects.select_for_update()
            .filter(user=user, purpose=purpose, consumed_at__isnull=True)
            .order_by("-created_at")
            .first()
        )
        if record is None or record.email.lower() != (email or "").strip().lower():
            return MISSING, record

        if record.expires_at <= now:
            record.consumed_at = now
            record.save(update_fields=["consumed_at"])
            return EXPIRED, record

        if record.attempts >= OTP_MAX_ATTEMPTS:
            record.consumed_at = now
            record.save(update_fields=["consumed_at"])
            return LOCKED, record

        if not check_password(code or "", record.code_hash):
            record.attempts += 1
            update = ["attempts"]
            if record.attempts >= OTP_MAX_ATTEMPTS:
                update.append("consumed_at")
                record.consumed_at = now
            record.save(update_fields=update)
            return MISMATCH, record

        record.consumed_at = now
        record.save(update_fields=["consumed_at"])
        return OK, record
