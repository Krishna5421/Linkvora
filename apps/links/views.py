"""Link management pages."""

from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods, require_GET

from apps.analytics.models import ClickEvent
from apps.campaigns.models import Campaign
from apps.core.models import Activity
from apps.core.utils import absolute_short_url, record_activity
from apps.developers.services import dispatch_event
from apps.folders.models import Folder
from apps.notifications.helpers import ensure_expiry_notifications
from apps.qrcodes.models import QRCode

from .models import ShortLink
from .serializers import LinkCreateSerializer


@login_required
@ensure_csrf_cookie
@require_GET
def dashboard(request):
    user = request.user
    ensure_expiry_notifications(user)
    now = timezone.now()
    links = ShortLink.objects.filter(owner=user)

    # One aggregate covers every counter (six separate queries before).
    totals = links.aggregate(
        total=Count("id"),
        clicks=Sum("clicks_count"),
        active=Count(
            "id",
            filter=Q(status="active") & (Q(expires_at__isnull=True) | Q(expires_at__gt=now)),
        ),
        expired=Count("id", filter=Q(status="active", expires_at__lte=now)),
        disabled=Count("id", filter=Q(status="disabled")),
        archived=Count("id", filter=Q(status="archived")),
    )
    counts = {
        "total": totals["total"] or 0,
        "clicks": totals["clicks"] or 0,
        "active": totals["active"] or 0,
        "expired": totals["expired"] or 0,
        "disabled": totals["disabled"] or 0,
        "archived": totals["archived"] or 0,
        "qr": QRCode.objects.filter(owner=user).count(),
        "campaigns": Campaign.objects.filter(owner=user).exclude(status="archived").count(),
        "folders": Folder.objects.filter(owner=user).count(),
    }

    unique_visitors = (
        ClickEvent.objects.filter(link__owner=user, is_bot=False)
        .values("visitor_hash")
        .distinct()
        .count()
    )
    counts["unique_visitors"] = unique_visitors

    top_links = list(links.order_by("-clicks_count")[:5])
    top_max = max([link.clicks_count for link in top_links], default=1) or 1
    recent_activity = list(Activity.objects.filter(actor=user)[:8])
    recent_clicks = list(
        ClickEvent.objects.filter(link__owner=user, is_bot=False)
        .select_related("link")
        .order_by("-clicked_at")[:6]
    )
    expiring = list(
        links.filter(
            status="active",
            expires_at__gt=now,
            expires_at__lte=now + timedelta(days=7),
        ).order_by("expires_at")[:4]
    )

    return render(
        request,
        "dashboard/overview.html",
        {
            "counts": counts,
            "top_links": top_links,
            "top_max": top_max,
            "recent_activity": recent_activity,
            "recent_clicks": recent_clicks,
            "expiring": expiring,
            "nav": "dashboard",
            "page_title": "Dashboard — Linkvora",
            "welcome": request.GET.get("welcome") == "1" or counts["total"] == 0,
        },
    )


@login_required
@ensure_csrf_cookie
@require_GET
def link_list(request):
    user = request.user
    now = timezone.now()
    base = ShortLink.objects.filter(owner=user)
    totals = base.aggregate(
        all=Count("id"),
        active=Count(
            "id",
            filter=Q(status="active") & (Q(expires_at__isnull=True) | Q(expires_at__gt=now)),
        ),
        expired=Count("id", filter=Q(status="active", expires_at__lte=now)),
        disabled=Count("id", filter=Q(status="disabled")),
        archived=Count("id", filter=Q(status="archived")),
    )
    counts = {key: value or 0 for key, value in totals.items()}
    return render(
        request,
        "links/list.html",
        {
            "counts": counts,
            "folders": Folder.objects.filter(owner=user),
            "campaigns": Campaign.objects.filter(owner=user).exclude(status="archived"),
            "nav": "links",
            "page_title": "All links — Linkvora",
        },
    )


@login_required
@ensure_csrf_cookie
@require_http_methods(["GET", "POST"])
def link_create(request):
    user = request.user
    folders = Folder.objects.filter(owner=user)
    campaigns = Campaign.objects.filter(owner=user).exclude(status="archived")

    if request.method == "POST":
        payload = {
            "url": request.POST.get("url", ""),
            "alias": request.POST.get("alias", ""),
            "description": request.POST.get("description", ""),
            "folder_id": request.POST.get("folder") or None,
            "campaign_id": request.POST.get("campaign") or None,
            "expires_at": request.POST.get("expires_at") or None,
            "password": request.POST.get("password", ""),
        }
        serializer = LinkCreateSerializer(
            data=payload,
            context={"request": request, "owner": user, "source": "web"},
        )
        if serializer.is_valid():
            link = serializer.save()
            record_activity(
                user,
                "link_created",
                f"Created /{link.alias}/",
                link.description or link.original_url,
                f"/links/{link.alias}/",
            )
            dispatch_event(
                user,
                "link.created",
                {
                    "alias": link.alias,
                    "short_url": absolute_short_url(request, link.alias),
                    "destination": link.original_url,
                    "status": link.effective_status,
                    "clicks": 0,
                },
            )
            messages.success(request, f"Link created: /{link.alias}/")
            return redirect(f"/links/{link.alias}/")

        first_error = next((msg for errors in serializer.errors.values() for msg in errors), None)
        messages.error(request, str(first_error[0]) if isinstance(first_error, list) else (first_error or "Please check the form."))

    return render(
        request,
        "links/create.html",
        {
            "folders": folders,
            "campaigns": campaigns,
            "nav": "create",
            "page_title": "Create a link — Linkvora",
            "form_data": request.POST if request.method == "POST" else {},
        },
    )


@login_required
@ensure_csrf_cookie
@require_GET
def link_detail(request, alias):
    link = get_object_or_404(
        ShortLink.objects.with_relations(), alias=alias, owner=request.user
    )
    now = timezone.now()
    last_30 = now - timedelta(days=30)
    clicks = link.clicks.filter(is_bot=False)
    stats = {
        "total": link.clicks_count,
        "unique": clicks.values("visitor_hash").distinct().count(),
        "last_30": clicks.filter(clicked_at__gte=last_30).count(),
        "last_click": link.last_clicked_at,
    }
    recent_clicks = list(clicks.select_related("link").order_by("-clicked_at")[:12])
    distribution = list(
        clicks.values("device").annotate(total=Count("id")).order_by("-total")
    )
    qr_codes = link.qr_codes.filter(owner=request.user)[:6]

    return render(
        request,
        "links/detail.html",
        {
            "link": link,
            "stats": stats,
            "recent_clicks": recent_clicks,
            "distribution": distribution,
            "qr_codes": qr_codes,
            "folders": Folder.objects.filter(owner=request.user),
            "campaigns": Campaign.objects.filter(owner=request.user).exclude(status="archived"),
            "short_url": absolute_short_url(request, link.alias),
            "nav": "links",
            "page_title": f"/{link.alias}/ — Linkvora",
        },
    )
