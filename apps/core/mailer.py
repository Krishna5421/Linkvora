"""Transactional email — one transport, one code path.

Production sends through the Brevo transactional API (``BREVO_API_KEY``). Local
development renders the same templates and hands them to Django's console
backend, so nothing leaves the machine and no third-party service is needed.

Every workflow goes through :func:`send_email`, which:

* renders ``templates/emails/<kind>.html`` and ``.txt`` (HTML + plain text),
* returns the Brevo ``messageId`` when the API accepts the message,
* retries only genuinely temporary failures (429/5xx, network/timeout),
* never raises: a failed email must not break registration, login or deletion,
* never logs a message body, the API key, or an unmasked recipient address.

API acceptance is not delivery. Brevo accepts a message, then delivers, defers
or bounces it at SMTP level (sent, deferred, blocked, invalid). Only Brevo's
transactional log shows the final outcome, so callers must not tell a user that
an email "was delivered" based on this module alone.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from email.utils import parseaddr

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

logger = logging.getLogger("linkvora.email")

BREVO_ENDPOINT = "https://api.brevo.com/v3/smtp/email"
# Kept deliberately short: this runs inside a web request. Vercel gives the
# function 30 s, and registration sends two emails.
TRANSPORT_TIMEOUT = 5
# One retry for transient failures only.
MAX_ATTEMPTS = 2
RETRY_PAUSE = 0.25


class EmailResult:
    """Outcome of one delivery attempt, kept small so callers can log it."""

    __slots__ = ("sent", "transport", "detail", "message_id", "status")

    def __init__(
        self,
        sent: bool,
        transport: str,
        detail: str = "",
        *,
        message_id: str = "",
        status: int | None = None,
    ) -> None:
        self.sent = sent
        self.transport = transport
        self.detail = detail
        self.message_id = message_id
        self.status = status

    @property
    def retryable(self) -> bool:
        """Temporary failures may be retried; permanent ones never are."""
        if self.sent:
            return False
        if self.status is None:
            return True  # network error, DNS failure, timeout
        return self.status in {408, 425, 429, 500, 502, 503, 504}

    def __bool__(self) -> bool:  # pragma: no cover - convenience
        return self.sent


def _mask(address: str) -> str:
    """Log-safe recipient: ``av***@example.com``."""
    address = (address or "").strip()
    if "@" not in address:
        return "***"
    local, domain = address.split("@", 1)
    return f"{local[:2]}***@{domain}"


def sender_identity() -> tuple[str, str]:
    """Return ``(name, address)`` parsed from ``DEFAULT_FROM_EMAIL``."""
    name, address = parseaddr(settings.DEFAULT_FROM_EMAIL or "")
    if not address:
        name, address = settings.EMAIL_SENDER_NAME, settings.EMAIL_SENDER_ADDRESS
    return (name or settings.SITE_NAME, address)


def active_delivery() -> str:
    """Resolve the transport at call time so tests can override settings."""
    # Tests (and explicit deployments) pin a Django backend; never reach Brevo.
    if getattr(settings, "EMAIL_DELIVERY", "") == "django":
        return "django"
    if getattr(settings, "BREVO_API_KEY", ""):
        return "brevo"
    if "console" in (settings.EMAIL_BACKEND or ""):
        return "console"
    return "django"


def _base_context() -> dict:
    return {
        "site_name": settings.SITE_NAME,
        "site_tagline": settings.SITE_TAGLINE,
        "site_url": settings.SITE_URL or "",
        "support_email": settings.SUPPORT_EMAIL,
        "preheader": "",
    }


def _send_brevo(subject: str, to_email: str, html: str, text: str, reply_to: str | None) -> EmailResult:
    name, address = sender_identity()
    payload = {
        "sender": {"name": name, "email": address},
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html,
        "textContent": text,
        "headers": {"X-Mailer": "Linkvora"},
    }
    if reply_to:
        payload["replyTo"] = {"email": reply_to}

    request = urllib.request.Request(
        BREVO_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "content-type": "application/json",
            "api-key": settings.BREVO_API_KEY,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TRANSPORT_TIMEOUT) as response:
            raw = response.read(2048)
        try:
            message_id = (json.loads(raw or b"{}") or {}).get("messageId", "") or ""
        except ValueError:
            message_id = ""
        return EmailResult(True, "brevo", status=201, message_id=str(message_id))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read(400).decode("utf-8", "ignore")
        except Exception:  # pragma: no cover - body may be unreadable
            detail = ""
        # Brevo replies with {"code": "...", "message": "..."} — safe to log,
        # it never contains the API key.
        return EmailResult(False, "brevo", f"http {exc.code} {detail[:300]}", status=exc.code)
    except Exception as exc:  # network, DNS, TLS, timeout
        return EmailResult(False, "brevo", f"{type(exc).__name__}: {exc}"[:300])


def _send_django(subject: str, to_email: str, html: str, text: str, reply_to: str | None) -> EmailResult:
    """Local/console (and test) path — never used when Brevo is configured."""
    message = EmailMultiAlternatives(
        subject=subject,
        body=text,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to_email],
        reply_to=[reply_to] if reply_to else None,
    )
    message.attach_alternative(html, "text/html")
    try:
        message.send(fail_silently=False)
        return EmailResult(True, "console")
    except Exception as exc:
        return EmailResult(False, "console", f"{type(exc).__name__}: {exc}"[:300])


def send_email(
    kind: str,
    to_email: str,
    subject: str,
    context: dict | None = None,
    *,
    reply_to: str | None = None,
    max_attempts: int | None = None,
) -> bool:
    """Render ``emails/<kind>.html`` + ``.txt`` and deliver them.

    Returns ``True`` only when a transport accepted the message. Delivery
    failures are logged and swallowed: they must never break the request that
    triggered them.
    """
    to_email = (to_email or "").strip()
    if not to_email or "@" not in to_email:
        logger.warning("Skipped %s email: invalid recipient", kind)
        return False

    delivery = active_delivery()
    if delivery == "console":
        logger.info(
            "Email not configured (no BREVO_API_KEY) — %s for %s not sent",
            kind,
            _mask(to_email),
        )
        return False

    payload = _base_context()
    payload.update(context or {})

    try:
        html = render_to_string(f"emails/{kind}.html", payload)
        text = render_to_string(f"emails/{kind}.txt", payload)
    except Exception:
        logger.exception("Email template failure: %s", kind)
        return False

    attempts = max(1, max_attempts or MAX_ATTEMPTS)
    result = EmailResult(False, delivery, "not attempted")
    for attempt in range(1, attempts + 1):
        if delivery == "brevo":
            result = _send_brevo(subject, to_email, html, text, reply_to)
        else:
            result = _send_django(subject, to_email, html, text, reply_to)

        if result.sent:
            logger.info(
                "%s accepted %s email for %s (messageId=%s)",
                result.transport,
                kind,
                _mask(to_email),
                result.message_id or "n/a",
            )
            return True

        if attempt < attempts and result.retryable:
            time.sleep(RETRY_PAUSE)
            continue
        break

    logger.error(
        "Failed to send %s email for %s via %s after %s attempt(s): %s",
        kind,
        _mask(to_email),
        result.transport,
        attempt,
        result.detail,
    )
    return False
