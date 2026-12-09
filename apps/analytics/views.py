"""Analytics pages and CSV export."""

import csv

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from apps.core.ratelimit import check_rate_limit
from apps.links.models import ShortLink

from .services import RANGE_CHOICES, export_rows, parse_range


@login_required
@ensure_csrf_cookie
@require_GET
def overview(request):
    return render(
        request,
        "analytics/overview.html",
        {
            "range_choices": RANGE_CHOICES,
            "links": ShortLink.objects.filter(owner=request.user)
            .exclude(status="archived")
            .order_by("-clicks_count")[:40],
            "nav": "analytics",
            "page_title": "Analytics — Linkvora",
        },
    )


@login_required
@ensure_csrf_cookie
@require_GET
def link_analytics(request, alias):
    link = get_object_or_404(ShortLink, alias=alias, owner=request.user)
    return render(
        request,
        "analytics/link.html",
        {
            "link": link,
            "range_choices": RANGE_CHOICES,
            "nav": "analytics",
            "page_title": f"Analytics · /{link.alias}/ — Linkvora",
        },
    )


@login_required
@require_GET
def export_csv(request):
    limit = check_rate_limit("export", f"user:{request.user.pk}", 10)
    if not limit.allowed:
        return HttpResponse("Too many exports. Please wait a few minutes.", status=429, content_type="text/plain")

    rng = parse_range(request.GET)
    link = None
    alias = request.GET.get("link")
    if alias:
        link = get_object_or_404(ShortLink, alias=alias, owner=request.user)

    rows = export_rows(request.user, rng, link)
    filename = f"linkvora-analytics-{rng['start_date']}-to-{rng['end_date']}.csv"

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "no-store"

    writer = csv.writer(response)
    writer.writerow(
        ["short_url", "destination", "clicked_at", "referrer", "device", "os", "browser", "is_bot"]
    )
    for event in rows.iterator(chunk_size=2000):
        writer.writerow(
            [
                event.link.public_url,
                event.link.original_url,
                timezone.localtime(event.clicked_at).isoformat(timespec="seconds"),
                event.referrer,
                event.device,
                event.os,
                event.browser,
                "yes" if event.is_bot else "no",
            ]
        )
    return response
