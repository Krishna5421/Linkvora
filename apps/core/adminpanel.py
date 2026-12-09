"""Staff-only administration dashboard for Linkvora."""

from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.analytics.models import ClickEvent
from apps.developers.models import APIKey, Webhook, WebhookDelivery
from apps.links.models import ShortLink
from apps.notifications.helpers import notify

from .models import Activity, AuditLog, ReportedLink
from .utils import log_audit

PAGE_SIZE = 25


def _staff_required(view):
    return staff_member_required(view, login_url="/login/")


def _page(request, queryset, size=PAGE_SIZE):
    paginator = Paginator(queryset, size)
    return paginator.get_page(request.GET.get("page"))


@_staff_required
@require_GET
def dashboard(request):
    from apps.accounts.models import User

    now = timezone.now()
    week_ago = now - timezone.timedelta(days=7)

    totals = {
        "users": User.objects.count(),
        "new_users": User.objects.filter(date_joined__gte=week_ago).count(),
        "links": ShortLink.objects.count(),
        "links_week": ShortLink.objects.filter(created_at__gte=week_ago).count(),
        "clicks": ClickEvent.objects.filter(is_bot=False).count(),
        "clicks_week": ClickEvent.objects.filter(is_bot=False, clicked_at__gte=week_ago).count(),
        "reports": ReportedLink.objects.filter(status__in=["new", "reviewing"]).count(),
        "disabled": ShortLink.objects.filter(status="disabled").count(),
        "webhook_failures": WebhookDelivery.objects.filter(success=False).count(),
    }

    context = {
        "totals": totals,
        "recent_reports": ReportedLink.objects.select_related("link").order_by("-created_at")[:6],
        "recent_links": ShortLink.objects.select_related("owner").order_by("-created_at")[:8],
        "audit_entries": AuditLog.objects.select_related("actor").order_by("-created_at")[:8],
        "top_domains": (
            ShortLink.objects.exclude(domain="")
            .values("domain")
            .annotate(total=Count("id"))
            .order_by("-total")[:8]
        ),
        "page_title": "Admin overview — Linkvora",
        "admin_section": "overview",
    }
    return render(request, "adminpanel/dashboard.html", context)


@_staff_required
@require_GET
def users(request):
    from apps.accounts.models import User

    qs = User.objects.all().order_by("-date_joined")
    query = (request.GET.get("q") or "").strip()
    if query:
        qs = qs.filter(
            Q(username__icontains=query)
            | Q(email__icontains=query)
            | Q(full_name__icontains=query)
        )
    qs = qs.annotate(link_total=Count("links", distinct=True))
    return render(
        request,
        "adminpanel/users.html",
        {
            "page": _page(request, qs),
            "query": query,
            "page_title": "Users — Linkvora admin",
            "admin_section": "users",
        },
    )


@_staff_required
@require_POST
def user_action(request, user_id):
    from apps.accounts.models import User

    user = get_object_or_404(User, pk=user_id)
    action = request.POST.get("action")

    if user == request.user and action in {"deactivate", "make_staff", "remove_staff"}:
        return redirect("/admin-panel/users/?error=self")
    if user.is_superuser and not request.user.is_superuser:
        return redirect("/admin-panel/users/?error=protected")

    if action == "deactivate":
        user.is_active = False
        user.save(update_fields=["is_active"])
        log_audit(request.user, "user.deactivated", user, f"@{user.username}", request)
    elif action == "activate":
        user.is_active = True
        user.save(update_fields=["is_active"])
        log_audit(request.user, "user.activated", user, f"@{user.username}", request)
    elif action == "make_staff" and request.user.is_superuser:
        user.is_staff = True
        user.save(update_fields=["is_staff"])
        log_audit(request.user, "user.granted_staff", user, f"@{user.username}", request)
    elif action == "remove_staff" and request.user.is_superuser:
        user.is_staff = False
        user.save(update_fields=["is_staff"])
        log_audit(request.user, "user.revoked_staff", user, f"@{user.username}", request)

    return redirect("/admin-panel/users/")


@_staff_required
@require_GET
def links(request):
    qs = (
        ShortLink.objects.select_related("owner")
        .annotate(report_count=Count("reports", distinct=True))
        .order_by("-created_at")
    )
    query = (request.GET.get("q") or "").strip()
    if query:
        qs = qs.filter(
            Q(original_url__icontains=query)
            | Q(alias__icontains=query)
            | Q(domain__icontains=query)
        )
    status = request.GET.get("status")
    if status in {"active", "disabled", "archived"}:
        qs = qs.filter(status=status)
    if request.GET.get("reported") == "1":
        qs = qs.filter(reports__isnull=False).distinct()

    return render(
        request,
        "adminpanel/links.html",
        {
            "page": _page(request, qs),
            "query": query,
            "status": status or "",
            "reported": request.GET.get("reported") == "1",
            "page_title": "Links — Linkvora admin",
            "admin_section": "links",
        },
    )


@_staff_required
@require_POST
def link_action(request, link_id):
    link = get_object_or_404(ShortLink, pk=link_id)
    action = request.POST.get("action")

    if action == "disable":
        link.status = ShortLink.STATUS_DISABLED
        link.save(update_fields=["status", "updated_at"])
        if link.owner:
            notify(
                link.owner,
                "security",
                "Link disabled by moderation",
                f"Your link /{link.alias}/ was disabled after a trust and safety review.",
                "/links/?status=disabled",
            )
        log_audit(request.user, "link.disabled", link, f"/{link.alias}/", request)
    elif action == "enable":
        link.status = ShortLink.STATUS_ACTIVE
        link.save(update_fields=["status", "updated_at"])
        log_audit(request.user, "link.enabled", link, f"/{link.alias}/", request)
    elif action == "archive":
        link.archive()
        log_audit(request.user, "link.archived", link, f"/{link.alias}/", request)

    next_url = request.POST.get("next") or "/admin-panel/links/"
    return redirect(next_url)


@_staff_required
@require_GET
def reports(request):
    qs = ReportedLink.objects.select_related("link", "reporter").order_by("-created_at")
    status = request.GET.get("status", "open")
    if status == "open":
        qs = qs.filter(status__in=["new", "reviewing"])
    elif status in {"new", "reviewing", "resolved", "dismissed"}:
        qs = qs.filter(status=status)
    return render(
        request,
        "adminpanel/reports.html",
        {
            "page": _page(request, qs),
            "status": status,
            "page_title": "Reported links — Linkvora admin",
            "admin_section": "reports",
        },
    )


@_staff_required
@require_POST
def report_action(request, report_id):
    report = get_object_or_404(ReportedLink.objects.select_related("link"), pk=report_id)
    action = request.POST.get("action")
    note = (request.POST.get("note") or "")[:300]

    if action in {"resolved", "dismissed", "reviewing"}:
        report.status = action
        report.reviewed_by = request.user
        report.reviewed_at = timezone.now()
        report.resolution_note = note
        report.save(update_fields=["status", "reviewed_by", "reviewed_at", "resolution_note"])
        log_audit(request.user, f"report.{action}", report, note, request)

    if action == "resolved" and request.POST.get("disable_link") == "1":
        link = report.link
        link.status = ShortLink.STATUS_DISABLED
        link.save(update_fields=["status", "updated_at"])
        if link.owner:
            notify(
                link.owner,
                "security",
                "Link disabled after a report",
                f"Your link /{link.alias}/ was disabled following a trust and safety review.",
                "/links/?status=disabled",
            )
        log_audit(request.user, "link.disabled_for_report", link, f"/{link.alias}/", request)

    return redirect(request.POST.get("next") or "/admin-panel/reports/")


@_staff_required
@require_GET
def domains(request):
    rows = (
        ShortLink.objects.exclude(domain="")
        .values("domain")
        .annotate(
            total=Count("id"),
            disabled=Count("id", filter=Q(status="disabled")),
            flagged=Count("id", filter=Q(reports__isnull=False), distinct=True),
            clicks=Sum("clicks_count"),
        )
        .order_by("-flagged", "-disabled", "-total")[:100]
    )
    return render(
        request,
        "adminpanel/domains.html",
        {
            "rows": rows,
            "page_title": "Suspicious domains — Linkvora admin",
            "admin_section": "domains",
        },
    )


@_staff_required
@require_GET
def api_usage(request):
    keys = APIKey.objects.select_related("user").order_by("-request_count")[:50]
    deliveries = WebhookDelivery.objects.select_related("webhook").order_by("-created_at")[:25]
    totals = {
        "keys": APIKey.objects.filter(is_active=True).count(),
        "requests": APIKey.objects.aggregate(total=Sum("request_count"))["total"] or 0,
        "webhooks": Webhook.objects.filter(is_active=True).count(),
        "failures": WebhookDelivery.objects.filter(success=False).count(),
    }
    return render(
        request,
        "adminpanel/api_usage.html",
        {
            "keys": keys,
            "deliveries": deliveries,
            "totals": totals,
            "page_title": "API usage — Linkvora admin",
            "admin_section": "api",
        },
    )


@_staff_required
@require_GET
def activity(request):
    qs = Activity.objects.select_related("actor").order_by("-created_at")
    kind = request.GET.get("kind")
    if kind:
        qs = qs.filter(kind=kind)
    return render(
        request,
        "adminpanel/activity.html",
        {
            "page": _page(request, qs),
            "kind": kind or "",
            "kinds": Activity.KINDS,
            "page_title": "System activity — Linkvora admin",
            "admin_section": "activity",
        },
    )


@_staff_required
@require_GET
def audit(request):
    qs = AuditLog.objects.select_related("actor").order_by("-created_at")
    query = (request.GET.get("q") or "").strip()
    if query:
        qs = qs.filter(Q(action__icontains=query) | Q(detail__icontains=query))
    return render(
        request,
        "adminpanel/audit.html",
        {
            "page": _page(request, qs),
            "query": query,
            "page_title": "Audit log — Linkvora admin",
            "admin_section": "audit",
        },
    )
