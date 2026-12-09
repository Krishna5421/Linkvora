"""Developer pages: API keys, webhooks and documentation."""

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from .models import APIKey, Webhook
from .services import EVENTS


@login_required
@ensure_csrf_cookie
@require_GET
def api_keys(request):
    keys = APIKey.objects.filter(user=request.user)
    return render(
        request,
        "developers/keys.html",
        {
            "keys": keys,
            "active_count": keys.filter(is_active=True).count(),
            "total_requests": sum(key.request_count for key in keys),
            "last_used": max(
                (key.last_used_at for key in keys if key.last_used_at), default=None
            ),
            "page_title": "API keys — Linkvora",
            "developers_section": "keys",
        },
    )


@login_required
@ensure_csrf_cookie
@require_GET
def webhooks(request):
    hooks = Webhook.objects.filter(user=request.user)
    return render(
        request,
        "developers/webhooks.html",
        {
            "webhooks": hooks,
            "events": Webhook.EVENT_CHOICES,
            "page_title": "Webhooks — Linkvora",
            "developers_section": "webhooks",
        },
    )


@require_GET
def docs(request):
    return render(
        request,
        "developers/docs.html",
        {
            "events": EVENTS,
            "api_base": f"{settings.SITE_URL}/api",
            "page_title": "Developer documentation — Linkvora",
            "developers_section": "docs",
        },
    )
