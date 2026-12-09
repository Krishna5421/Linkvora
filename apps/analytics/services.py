"""Aggregations for Linkvora analytics (click, device, browser, referrer trends)."""

from datetime import timedelta

from django.db.models import Count, Q
from django.db.models.functions import ExtractHour, TruncDate, TruncHour
from django.utils import timezone
from django.utils.dateparse import parse_date

from apps.links.models import ShortLink

from .models import ClickEvent

RANGE_CHOICES = [
    ("24h", "Last 24 hours"),
    ("7d", "Last 7 days"),
    ("30d", "Last 30 days"),
    ("90d", "Last 90 days"),
    ("custom", "Custom range"),
]
DEFAULT_RANGE = "7d"
MAX_CUSTOM_DAYS = 366


def parse_range(params) -> dict:
    """Resolve ?range= into concrete aware datetimes."""
    key = (params.get("range") or DEFAULT_RANGE).strip()
    now = timezone.now()

    if key == "custom":
        start_date = parse_date(params.get("start") or "")
        end_date = parse_date(params.get("end") or "")
        if start_date and end_date:
            if end_date < start_date:
                start_date, end_date = end_date, start_date
            if (end_date - start_date).days > MAX_CUSTOM_DAYS:
                start_date = end_date - timedelta(days=MAX_CUSTOM_DAYS)
            start = timezone.make_aware(
                timezone.datetime.combine(start_date, timezone.datetime.min.time())
            )
            end = timezone.make_aware(
                timezone.datetime.combine(end_date, timezone.datetime.max.time())
            )
            days = (end - start).days + 1
            return {
                "key": "custom",
                "start": start,
                "end": end,
                "days": days,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "label": f"{start_date:%d %b} – {end_date:%d %b %Y}",
            }
        key = DEFAULT_RANGE

    spans = {"24h": timedelta(hours=24), "7d": timedelta(days=7), "30d": timedelta(days=30), "90d": timedelta(days=90)}
    span = spans.get(key, spans["7d"])
    start = now - span
    label = dict(RANGE_CHOICES).get(key, "Last 7 days")
    return {
        "key": key,
        "start": start,
        "end": now,
        "days": max(1, span.days),
        "start_date": timezone.localtime(start).date().isoformat(),
        "end_date": timezone.localtime(now).date().isoformat(),
        "label": label,
    }


def _bucket_series(queryset, rng) -> list[dict]:
    hourly = rng["key"] == "24h"
    if hourly:
        rows = (
            queryset.annotate(bucket=TruncHour("clicked_at"))
            .values("bucket")
            .annotate(clicks=Count("id"), visitors=Count("visitor_hash", distinct=True))
            .order_by("bucket")
        )
        data = {row["bucket"]: row for row in rows if row["bucket"]}
        cursor = rng["start"].replace(minute=0, second=0, microsecond=0)
        end = rng["end"]
        series = []
        while cursor <= end:
            row = data.get(cursor)
            series.append(
                {
                    "label": timezone.localtime(cursor).strftime("%H:%M"),
                    "date": cursor.isoformat(),
                    "clicks": row["clicks"] if row else 0,
                    "visitors": row["visitors"] if row else 0,
                }
            )
            cursor += timedelta(hours=1)
        return series

    rows = (
        queryset.annotate(bucket=TruncDate("clicked_at"))
        .values("bucket")
        .annotate(clicks=Count("id"), visitors=Count("visitor_hash", distinct=True))
        .order_by("bucket")
    )
    data = {row["bucket"]: row for row in rows if row["bucket"]}
    cursor = timezone.localtime(rng["start"]).date()
    last = timezone.localtime(rng["end"]).date()
    series = []
    while cursor <= last:
        row = data.get(cursor)
        series.append(
            {
                "label": cursor.strftime("%d %b"),
                "date": cursor.isoformat(),
                "clicks": row["clicks"] if row else 0,
                "visitors": row["visitors"] if row else 0,
            }
        )
        cursor += timedelta(days=1)
    return series


def _breakdown(queryset, field: str, limit: int = 6) -> list[dict]:
    rows = (
        queryset.values(field)
        .annotate(total=Count("id"))
        .order_by("-total")[:limit]
    )
    return [
        {"label": (row[field] or "Unknown"), "value": row["total"]}
        for row in rows
        if row["total"]
    ]


def _hourly_distribution(queryset) -> list[dict]:
    rows = (
        queryset.annotate(hour=ExtractHour("clicked_at"))
        .values("hour")
        .annotate(clicks=Count("id"))
    )
    mapping = {row["hour"]: row["clicks"] for row in rows if row["hour"] is not None}
    return [{"label": f"{hour:02d}:00", "clicks": mapping.get(hour, 0)} for hour in range(24)]


def _totals(queryset, links, now) -> dict:
    # Two aggregates instead of seven COUNT round-trips.
    click_totals = queryset.aggregate(
        clicks=Count("id"),
        unique=Count("visitor_hash", distinct=True),
    )
    link_totals = links.aggregate(
        total=Count("id"),
        active=Count(
            "id",
            filter=Q(status="active") & (Q(expires_at__isnull=True) | Q(expires_at__gt=now)),
        ),
        expired=Count("id", filter=Q(status="active", expires_at__lte=now)),
        archived=Count("id", filter=Q(status="archived")),
    )
    clicks = click_totals["clicks"] or 0
    unique = click_totals["unique"] or 0
    link_count = link_totals["total"] or 1
    return {
        "clicks": clicks,
        "unique_visitors": unique,
        "avg_clicks": round(clicks / link_count, 1),
        "links": link_totals["total"] or 0,
        "active_links": link_totals["active"] or 0,
        "expired_links": link_totals["expired"] or 0,
        "archived_links": link_totals["archived"] or 0,
    }


def analytics_overview(user, rng) -> dict:
    now = timezone.now()
    links = ShortLink.objects.filter(owner=user)
    all_clicks = ClickEvent.objects.filter(link__owner=user)
    clicks = all_clicks.filter(is_bot=False)
    in_range = clicks.filter(clicked_at__gte=rng["start"], clicked_at__lte=rng["end"])

    totals = _totals(in_range, links, now)
    duration = rng["end"] - rng["start"]
    prev_start = rng["start"] - duration
    # Previous-period and bot counters in a single round-trip.
    window = all_clicks.aggregate(
        previous=Count(
            "id",
            filter=Q(is_bot=False, clicked_at__gte=prev_start, clicked_at__lt=rng["start"]),
        ),
        bots=Count(
            "id",
            filter=Q(is_bot=True, clicked_at__gte=rng["start"], clicked_at__lte=rng["end"]),
        ),
    )
    prev_clicks = window["previous"] or 0
    totals["previous_clicks"] = prev_clicks
    totals["change_pct"] = (
        round(((totals["clicks"] - prev_clicks) / prev_clicks) * 100, 1) if prev_clicks else None
    )
    totals["bot_clicks"] = window["bots"] or 0

    top_links = [
        {
            "alias": row["link__alias"],
            "label": row["link__description"] or row["link__alias"],
            "clicks": row["clicks"],
        }
        for row in (
            in_range.values("link__alias", "link__description")
            .annotate(clicks=Count("id"))
            .order_by("-clicks")[:6]
        )
    ]

    return {
        "range": {
            "key": rng["key"],
            "label": rng["label"],
            "start": rng["start_date"],
            "end": rng["end_date"],
        },
        "totals": totals,
        "series": _bucket_series(in_range, rng),
        "devices": _breakdown(in_range, "device"),
        "browsers": _breakdown(in_range, "browser", 5),
        "referrers": _breakdown(in_range, "referrer", 6),
        "hourly": _hourly_distribution(in_range),
        "top_links": top_links,
        "unique_method": (
            "Unique visitors are an estimate: we count distinct salted, non-reversible visitor "
            "pseudonyms derived from a browser's IP and user agent. No raw IP addresses are stored."
        ),
        "bot_note": (
            "Crawler traffic is filtered using user-agent heuristics. Bot detection is imperfect, "
            "so clicks are close to — not exactly — human visitor counts."
        ),
    }


def link_analytics(link: ShortLink, rng) -> dict:
    now = timezone.now()
    duration = rng["end"] - rng["start"]
    prev_start = rng["start"] - duration
    start, end = rng["start"], rng["end"]
    # One aggregate supplies clicks, uniques, previous period and bots.
    counted = link.clicks.aggregate(
        clicks=Count("id", filter=Q(is_bot=False, clicked_at__gte=start, clicked_at__lte=end)),
        unique=Count(
            "visitor_hash",
            distinct=True,
            filter=Q(is_bot=False, clicked_at__gte=start, clicked_at__lte=end),
        ),
        previous=Count(
            "id", filter=Q(is_bot=False, clicked_at__gte=prev_start, clicked_at__lt=start)
        ),
        bots=Count("id", filter=Q(is_bot=True, clicked_at__gte=start, clicked_at__lte=end)),
    )
    in_range = link.clicks.filter(is_bot=False, clicked_at__gte=start, clicked_at__lte=end)
    prev_clicks = counted["previous"] or 0
    clicks_in_range = counted["clicks"] or 0

    totals = {
        "clicks": clicks_in_range,
        "unique_visitors": counted["unique"] or 0,
        "previous_clicks": prev_clicks,
        "change_pct": (
            round(((clicks_in_range - prev_clicks) / prev_clicks) * 100, 1)
            if prev_clicks
            else None
        ),
        "lifetime_clicks": link.clicks_count,
        "last_clicked_at": link.last_clicked_at.isoformat() if link.last_clicked_at else None,
        "bot_clicks": counted["bots"] or 0,
    }

    recent = [
        {
            "at": event.clicked_at.isoformat(),
            "referrer": event.referrer,
            "device": event.device,
            "browser": event.browser,
            "os": event.os,
            "is_bot": event.is_bot,
        }
        for event in link.clicks.all()[:15]
    ]

    return {
        "link": {
            "alias": link.alias,
            "short_url": link.public_url,
            "destination": link.original_url,
            "status": link.effective_status,
            "status_label": link.status_label,
            "created_at": link.created_at.isoformat(),
            "expires_at": link.expires_at.isoformat() if link.expires_at else None,
            "has_password": link.has_password,
        },
        "range": {
            "key": rng["key"],
            "label": rng["label"],
            "start": rng["start_date"],
            "end": rng["end_date"],
        },
        "totals": totals,
        "series": _bucket_series(in_range, rng),
        "devices": _breakdown(in_range, "device"),
        "browsers": _breakdown(in_range, "browser", 5),
        "referrers": _breakdown(in_range, "referrer", 6),
        "hourly": _hourly_distribution(in_range),
        "recent": recent,
        "unique_method": (
            "Estimated from distinct salted visitor pseudonyms within the selected range."
        ),
    }


def export_rows(user, rng, link=None):
    queryset = ClickEvent.objects.filter(
        link__owner=user, clicked_at__gte=rng["start"], clicked_at__lte=rng["end"]
    ).select_related("link")
    if link is not None:
        queryset = queryset.filter(link=link)
    return queryset.order_by("-clicked_at")[:50000]
