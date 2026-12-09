"""Short link redirect engine, expired/disabled pages and password gate."""

import logging
from urllib.parse import urlsplit

from django.conf import settings
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.analytics.models import ClickEvent
from apps.core.models import ReportedLink
from apps.core.ratelimit import check_rate_limit
from apps.core.utils import (
    client_ip,
    parse_user_agent,
    record_activity,
    referrer_label,
    visitor_hash,
)
from apps.developers.services import dispatch_event
from apps.notifications.helpers import notify

from .models import ShortLink

logger = logging.getLogger("linkvora")


def _find_link(alias: str):
    # Whitelist characters so the lookup can never be abused with wildcards.
    if not alias or not all(ch.isalnum() or ch in "-_" for ch in alias):
        return None
    link = ShortLink.objects.filter(alias=alias).first()
    if link is None:
        link = ShortLink.objects.filter(alias__iexact=alias).first()
    return link


def _render_link_state(request, link, *, status, title, message, template="links/state.html"):
    return render(
        request,
        template,
        {
            "link": link,
            "status_code": status,
            "heading": title,
            "description": message,
            "reasons": ReportedLink.REASON_CHOICES,
            "page_title": f"{title} — Linkvora",
            "body_class": "page-link-state",
            "short_url": link.public_url if link else "",
        },
        status=status,
    )


def _record_click(request, link: ShortLink) -> None:
    info = parse_user_agent(request.META.get("HTTP_USER_AGENT", ""))
    try:
        ClickEvent.objects.create(
            link=link,
            referrer=referrer_label(request)[:120],
            device=info["device"],
            os=info["os"],
            browser=info["browser"],
            is_bot=info["is_bot"],
            visitor_hash="" if info["is_bot"] else visitor_hash(request),
        )
        if not info["is_bot"]:
            ShortLink.objects.filter(pk=link.pk).update(
                clicks_count=link.clicks_count + 1, last_clicked_at=timezone.now()
            )
            if link.owner_id and link.clicks_count == 0:
                notify(
                    link.owner,
                    "first_click",
                    "Your first click is in",
                    f"/{link.alias}/ just received its first click.",
                    f"/links/{link.alias}/",
                )
                record_activity(
                    link.owner,
                    "link_clicked",
                    f"First click on /{link.alias}/",
                    referrer_label(request),
                    f"/analytics/link/{link.alias}/",
                )
            if link.owner_id:
                dispatch_event(
                    link.owner,
                    "link.clicked",
                    {
                        "alias": link.alias,
                        "short_url": link.public_url,
                        "destination": link.original_url,
                        "clicks": link.clicks_count + 1,
                        "referrer": referrer_label(request),
                        "device": info["device"],
                    },
                    background=True,
                )
    except Exception:  # pragma: no cover - analytics must never block a redirect
        logger.exception("Failed to record click for %s", link.alias)


@require_GET
def link_redirect(request, alias):
    link = _find_link(alias)
    if link is None:
        return _render_link_state(
            request,
            None,
            status=404,
            title="Link not found",
            message=(
                "We couldn't find this link. It may have been deleted, or the address "
                "might be mistyped."
            ),
        )

    if link.status == ShortLink.STATUS_ARCHIVED:
        return _render_link_state(
            request,
            link,
            status=410,
            title="Link removed",
            message="The owner of this link has removed it, so it no longer redirects.",
        )

    if link.status == ShortLink.STATUS_DISABLED:
        return _render_link_state(
            request,
            link,
            status=403,
            title="Link disabled",
            message=(
                "This link has been disabled by its owner or by Linkvora moderation and "
                "no longer redirects."
            ),
        )

    if link.is_expired:
        return _render_link_state(
            request,
            link,
            status=410,
            title="This link has expired",
            message="This link has expired and is no longer available.",
        )

    if link.has_password:
        unlocked = request.session.get(f"lv_unlock_{link.pk}")
        if not unlocked:
            return render(
                request,
                "links/password.html",
                {
                    "link": link,
                    "page_title": "Protected link — Linkvora",
                    "body_class": "page-link-state",
                },
            )

    scheme = urlsplit(link.original_url).scheme.lower()
    if scheme not in {"http", "https"}:
        logger.error("Refusing to redirect %s to unsafe scheme %r", link.alias, scheme)
        return _render_link_state(
            request,
            link,
            status=410,
            title="Link unavailable",
            message="This link's destination is not safe to open.",
        )

    _record_click(request, link)

    response = redirect(link.original_url, permanent=False)
    response["Cache-Control"] = "no-store, max-age=0"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


@require_POST
def unlock_link(request, alias):
    link = _find_link(alias)
    if link is None or not link.has_password:
        return redirect(f"/{alias}/")

    limit = check_rate_limit("password_gate", f"{client_ip(request)}:{link.pk}", settings.RATE_LIMITS["password_gate"])
    if not limit.allowed:
        return render(
            request,
            "links/password.html",
            {
                "link": link,
                "error": "Too many attempts. Please wait a few minutes and try again.",
                "page_title": "Protected link — Linkvora",
                "body_class": "page-link-state",
            },
            status=429,
        )

    password = request.POST.get("password", "")
    if link.check_link_password(password):
        request.session[f"lv_unlock_{link.pk}"] = True
        request.session.modified = True
        return redirect(reverse("short:redirect", args=[link.alias]))

    return render(
        request,
        "links/password.html",
        {
            "link": link,
            "error": "That password isn't right. Please try again.",
            "page_title": "Protected link — Linkvora",
            "body_class": "page-link-state",
        },
        status=401,
    )
