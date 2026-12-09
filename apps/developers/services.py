"""Webhook delivery with SSRF protection and HMAC signing."""

import hashlib
import hmac
import json
import logging
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone as dt_timezone

from django.conf import settings
from django.db import connections
from django.utils import timezone

from apps.core.utils import is_safe_public_host
from apps.notifications.helpers import notify

from .models import Webhook, WebhookDelivery

logger = logging.getLogger("linkvora")

EVENTS = [choice[0] for choice in Webhook.EVENT_CHOICES]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so a webhook cannot bounce into an internal network."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_webhook_url(url: str) -> tuple[bool, str]:
    try:
        parsed = urllib.parse.urlsplit((url or "").strip())
    except ValueError:
        return False, "That URL can't be parsed."
    if parsed.scheme not in {"http", "https"}:
        return False, "Webhook URLs must start with http:// or https://."
    if parsed.username or parsed.password:
        return False, "Webhook URLs can't contain credentials."
    host = parsed.hostname or ""
    if not host:
        return False, "That URL is missing a hostname."
    if not is_safe_public_host(host):
        return False, "Webhook URLs must point to a public server, not a private or internal address."
    if parsed.port and parsed.port not in {80, 443, 8000, 8080, 8443, 3000, 5000, 9000}:
        # Arbitrary ports are a common SSRF pivot; keep a small allowlist.
        return False, "Use a standard webhook port (80, 443 or a common development port)."
    return True, ""


def sign_payload(secret: str, timestamp: str, body: str) -> str:
    return hmac.new(
        secret.encode("utf-8"), f"{timestamp}.{body}".encode("utf-8"), hashlib.sha256
    ).hexdigest()


def new_secret() -> str:
    return "whsec_" + secrets.token_urlsafe(28)


def _post(url: str, body: str, headers: dict, timeout: int):
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, data=body.encode("utf-8"), method="POST", headers=headers)
    with opener.open(request, timeout=timeout) as response:
        content = response.read(400).decode("utf-8", "replace")
        return response.status, content


QUEUED_NOTE = "Queued for delivery after the response. Retry if it did not finish."


def deliver(
    webhook: Webhook,
    event: str,
    payload: dict,
    attempt: int = 1,
    delivery: WebhookDelivery | None = None,
) -> WebhookDelivery:
    """POST one event. ``delivery`` reuses a row that was queued up front."""
    if delivery is None:
        delivery = WebhookDelivery.objects.create(
            webhook=webhook, event=event, payload=payload, attempt=attempt
        )

    ok, error = validate_webhook_url(webhook.url)
    body = json.dumps(
        {
            "event": event,
            "created_at": datetime.now(dt_timezone.utc).isoformat(),
            "data": payload,
        },
        separators=(",", ":"),
        default=str,
    )
    timestamp = str(int(time.time()))

    if not ok:
        delivery.error = error
        delivery.save(update_fields=["error"])
        _record_failure(webhook, delivery)
        return delivery

    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Linkvora-Webhooks/1.0",
        "X-Linkvora-Event": event,
        "X-Linkvora-Delivery": str(delivery.pk),
        "X-Linkvora-Timestamp": timestamp,
        "X-Linkvora-Signature": "sha256=" + sign_payload(webhook.secret, timestamp, body),
    }

    try:
        status, snippet = _post(webhook.url, body, headers, settings.WEBHOOK_TIMEOUT_SECONDS)
        delivery.status_code = status
        delivery.response_snippet = snippet[:400]
        delivery.success = 200 <= status < 300
        if not delivery.success:
            delivery.error = f"Endpoint returned HTTP {status}."
    except urllib.error.HTTPError as exc:
        delivery.status_code = exc.code
        delivery.error = f"Endpoint returned HTTP {exc.code}."
    except Exception as exc:  # network, timeout, TLS, blocked redirect
        delivery.error = f"{type(exc).__name__}: {exc}"[:300]

    if delivery.success:
        delivery.error = ""
    delivery.save(
        update_fields=["status_code", "response_snippet", "success", "error"]
    )
    if delivery.success:
        Webhook.objects.filter(pk=webhook.pk).update(
            failure_count=0, last_triggered_at=timezone.now()
        )
    else:
        _record_failure(webhook, delivery)
    return delivery


def _record_failure(webhook: Webhook, delivery: WebhookDelivery) -> None:
    Webhook.objects.filter(pk=webhook.pk).update(
        failure_count=webhook.failure_count + 1, last_triggered_at=timezone.now()
    )
    if webhook.failure_count == 0:  # first failure since the last success
        notify(
            webhook.user,
            "webhook_failure",
            f"Webhook “{webhook.name}” failed",
            "We couldn't deliver a webhook event. Check the endpoint and retry from the developers page.",
            "/developers/webhooks/",
        )


def dispatch_event(user, event: str, payload: dict, *, background: bool = False) -> int:
    """Send an event to every subscribed webhook for a user."""
    if user is None or not getattr(user, "is_authenticated", False):
        return 0
    try:
        targets = [
            hook
            for hook in Webhook.objects.filter(user=user, is_active=True)
            if hook.subscribes_to(event)
        ][:5]
    except Exception:  # pragma: no cover
        logger.exception("Unable to load webhooks")
        return 0
    if not targets:
        return 0

    if not background:
        for hook in targets:
            try:
                deliver(hook, event, payload)
            except Exception:  # pragma: no cover
                logger.exception("Webhook delivery crashed")
        return len(targets)

    # A serverless function can freeze right after the response, so the daemon
    # thread may never finish. Record the attempt before the response is sent:
    # an unfinished delivery then stays in the history and can be retried from
    # the developers page instead of disappearing without a trace.
    queued = []
    for hook in targets:
        try:
            queued.append(
                (
                    hook,
                    WebhookDelivery.objects.create(
                        webhook=hook, event=event, payload=payload, error=QUEUED_NOTE
                    ),
                )
            )
        except Exception:  # pragma: no cover - queueing must not break the request
            logger.exception("Unable to queue webhook delivery")

    def run_queued():
        try:
            for hook, delivery in queued:
                try:
                    deliver(hook, event, payload, delivery=delivery)
                except Exception:  # pragma: no cover
                    logger.exception("Webhook delivery crashed")
        finally:
            connections.close_all()

    threading.Thread(target=run_queued, daemon=True, name="linkvora-webhook").start()
    return len(targets)


def retry_delivery(delivery: WebhookDelivery) -> WebhookDelivery:
    return deliver(delivery.webhook, delivery.event, delivery.payload, attempt=delivery.attempt + 1)


def sample_payload(event: str = "link.created") -> dict:
    return {
        "alias": "demo-link",
        "short_url": f"{settings.SITE_URL or 'https://linkvora.local'}/demo-link/",
        "destination": "https://example.com/a/long/path",
        "description": "Example link",
        "status": "active",
        "clicks": 42,
    }
