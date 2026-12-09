"""Notification helpers used across modules."""

import logging

from django.conf import settings
from django.utils import timezone

from apps.core.mailer import send_email

from .models import Notification, NotificationPreference

logger = logging.getLogger("linkvora")

CLICK_KINDS = {"first_click"}
EXPIRY_KINDS = {"expiry_soon", "expired"}
CAMPAIGN_KINDS = {"campaign"}


def notify(user, kind: str, title: str, message: str = "", url: str = "") -> Notification | None:
    """Create an in-app notification respecting the user's preferences."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    try:
        prefs, _ = NotificationPreference.objects.get_or_create(user=user)
        if not prefs.inapp_enabled:
            return None
        if kind in CLICK_KINDS and not prefs.click_alerts:
            return None
        if kind in EXPIRY_KINDS and not prefs.expiry_alerts:
            return None
        if kind in CAMPAIGN_KINDS and not prefs.campaign_alerts:
            return None

        notification = Notification.objects.create(
            user=user, kind=kind, title=title[:160], message=message[:400], url=url[:300]
        )

        if prefs.email_enabled and settings.EMAIL_CONFIGURED and kind not in CLICK_KINDS:
            base = settings.CANONICAL_URL
            send_email(
                "notification",
                user.email,
                subject=f"{settings.SITE_NAME} — {title}",
                context={
                    "display_name": user.display_name,
                    "title": title,
                    "body": message,
                    "action_url": f"{base}{url}" if base and url else url,
                    "action_label": "Open Linkvora",
                    "preheader": message[:140],
                },
                reply_to=settings.EMAIL_REPLY_TO or None,
            )
        return notification
    except Exception:  # pragma: no cover - notifications never break requests
        logger.exception("Unable to create notification")
        return None


def mark_all_read(user) -> int:
    return Notification.objects.filter(user=user, is_read=False).update(is_read=True)


def ensure_expiry_notifications(user) -> int:
    """Lazily generate expiry notifications (no background worker required).

    Called when a user loads their dashboard or notifications page, so expiry
    alerts appear without depending on a scheduler or serverless cron.
    """
    from apps.links.models import ShortLink

    if user is None or not getattr(user, "is_authenticated", False):
        return 0

    now = timezone.now()
    soon = now + timezone.timedelta(days=3)
    created = 0
    try:
        candidates = ShortLink.objects.filter(
            owner=user,
            status=ShortLink.STATUS_ACTIVE,
            expires_at__isnull=False,
            expires_at__lte=soon,
            expiry_notified_at__isnull=True,
        ).order_by("expires_at")[:25]

        for link in candidates:
            expired = link.expires_at <= now
            if expired:
                notify(
                    user,
                    "expired",
                    f"/{link.alias}/ has expired",
                    "The link no longer redirects. Edit it to set a new expiration date.",
                    f"/links/{link.alias}/",
                )
            else:
                notify(
                    user,
                    "expiry_soon",
                    f"/{link.alias}/ expires soon",
                    f"This link stops working on {link.expires_at:%d %b %Y, %H:%M}.",
                    f"/links/{link.alias}/",
                )
            ShortLink.objects.filter(pk=link.pk).update(expiry_notified_at=now)
            created += 1
    except Exception:  # pragma: no cover
        logger.exception("Expiry notification sweep failed")
    return created
