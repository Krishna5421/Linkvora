"""Public pages, health check, abuse reporting and error handlers."""

import logging
import secrets

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .forms import CONTACT_CATEGORIES, CONTACT_CATEGORY_LABELS, ContactForm
from .guests import get_guest_session
from .mailer import send_email
from .models import ReportedLink
from .ratelimit import check_rate_limit, rate_identity
from .utils import client_ip, public_origin

logger = logging.getLogger("linkvora")


@ensure_csrf_cookie
@require_GET
def landing(request):
    from apps.links.models import ShortLink

    guest = get_guest_session(request)
    guest_recent = []
    if guest:
        guest_recent = list(
            ShortLink.objects.filter(guest_session=guest).order_by("-created_at")[:5]
        )

    # The hero QR is identical for every visitor, so render it once per process
    # instead of rebuilding the PNG on every landing page request. The cache key
    # includes the origin so an old localhost QR can never be reused.
    hero_origin = public_origin(request)
    hero_cache_key = f"lv:hero_qr:{hero_origin}"
    hero_qr = cache.get(hero_cache_key)
    if not hero_qr:
        try:
            from apps.qrcodes.services import qr_data_uri

            hero_qr = qr_data_uri(hero_origin, "#080D19", "#FFFFFF", 360, "M")
            cache.set(hero_cache_key, hero_qr, 60 * 60 * 24)
        except Exception:  # QR art is decorative; never block the landing page
            hero_qr = ""

    return render(
        request,
        "landing/index.html",
        {
            "guest_recent": guest_recent,
            "hero_qr": hero_qr,
            "page_title": "Linkvora — Long Links. Short Stories.",
            "meta_description": (
                "Shorten, customise, organise and understand every link from one intelligent "
                "platform. QR codes, analytics, campaigns, UTM tools and link-in-bio pages."
            ),
            "body_class": "page-landing",
        },
    )


@require_GET
def features(request):
    return redirect("/#features")


@ensure_csrf_cookie
@require_GET
def tools(request):
    return render(
        request,
        "public/tools.html",
        {
            "page_title": "Free link tools — Linkvora",
            "meta_description": "Shorten links, build UTM campaigns and generate QR codes free, no account needed.",
            "body_class": "page-tools",
        },
    )


@require_GET
def about(request):
    return render(
        request,
        "public/about.html",
        {
            "page_title": "About Linkvora — Link management without the noise",
            "meta_description": (
                "What Linkvora is, why it exists, what it helps you do with links, and how it "
                "approaches simplicity, reliability, privacy and performance."
            ),
            "body_class": "page-public",
        },
    )


@require_GET
def privacy(request):
    return render(
        request,
        "public/privacy.html",
        {
            "page_title": "Privacy Policy — Linkvora",
            "meta_description": "What Linkvora stores, why it stores it, how long it is kept, and the controls you have over your data.",
            "body_class": "page-public",
        },
    )


@require_GET
def terms(request):
    return render(
        request,
        "public/terms.html",
        {
            "page_title": "Terms of Service — Linkvora",
            "meta_description": "The terms that apply when you use Linkvora to shorten, manage and analyse links.",
            "body_class": "page-public",
        },
    )


@ensure_csrf_cookie
def contact(request):
    """Contact page with a rate-limited message form."""
    valid_categories = {key for key, _ in CONTACT_CATEGORIES}
    requested_category = (request.GET.get("category") or "").strip()
    initial = {"category": requested_category} if requested_category in valid_categories else {}

    form = ContactForm(initial=initial)
    success = False
    email_ready = bool(settings.EMAIL_CONFIGURED and (settings.SUPPORT_EMAIL or "").strip())

    if request.method == "POST":
        limit = check_rate_limit("contact", f"ip:{client_ip(request)}", 5, 3600)
        if not limit.allowed:
            form = ContactForm(request.POST)
            form.add_error(
                None,
                "Too many messages from this network. Please wait a little while and try again.",
            )
        elif (request.POST.get("website") or "").strip():
            # Spam trap was filled: accept the request without sending anything.
            success = True
            form = ContactForm()
        else:
            form = ContactForm(request.POST)
            if form.is_valid():
                if not email_ready:
                    form.add_error(
                        None,
                        "Online messages are temporarily unavailable. Please use the contact options on this page.",
                    )
                else:
                    data = form.cleaned_data
                    category_label = CONTACT_CATEGORY_LABELS[data["category"]]
                    sent = send_email(
                        "contact",
                        settings.SUPPORT_EMAIL,
                        subject=f"Contact form — {category_label}",
                        context={
                            "name": data["name"],
                            "email": data["email"],
                            "category_label": category_label,
                            "message": data["message"],
                            "submitted_at": timezone.localtime().strftime("%d %b %Y, %H:%M %Z"),
                            "preheader": f"New message from {data['name']} ({category_label}).",
                        },
                        reply_to=data["email"],
                    )
                    if sent:
                        success = True
                        form = ContactForm()
                    else:
                        form.add_error(
                            None,
                            "We couldn't send your message right now. Please try again, or use the email options on this page.",
                        )

    return render(
        request,
        "public/contact.html",
        {
            "form": form,
            "contact_success": success,
            "form_available": email_ready,
            "page_title": "Contact — Linkvora",
            "meta_description": (
                "Contact Linkvora for general questions, technical support, abuse reports, "
                "security vulnerability disclosure and feedback."
            ),
            "body_class": "page-public",
        },
    )


@require_GET
def health(request):
    """Liveness + readiness probe used by uptime monitors and load balancers.

    Always checks the database (503 when it is down) and the cache. Extra detail
    is only returned with a matching ``HEALTH_CHECK_TOKEN`` so a public probe
    cannot leak configuration.
    """
    status = {
        "status": "ok",
        "service": "linkvora",
        "time": timezone.now().isoformat(),
        "release": settings.RELEASE,
    }
    checks = {"database": "ok", "cache": "ok"}
    code = 200

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:  # pragma: no cover - only on real outages
        logger.exception("Health check database failure")
        checks["database"] = "unavailable"
        status["status"] = "degraded"
        code = 503

    try:
        cache.set("lv:health", "1", 10)
        if cache.get("lv:health") != "1":
            checks["cache"] = "degraded"
    except Exception:  # pragma: no cover - cache must never break the probe
        logger.warning("Health check cache failure", exc_info=True)
        checks["cache"] = "unavailable"
        if status["status"] == "ok":
            status["status"] = "degraded"

    checks["email"] = "configured" if settings.EMAIL_CONFIGURED else "not-configured"
    status.update(checks)

    token = request.GET.get("token", "")
    expected = settings.HEALTH_CHECK_TOKEN
    if token and expected and secrets.compare_digest(token, expected):
        status["detail"] = {
            "debug": settings.DEBUG,
            "email_delivery": settings.EMAIL_DELIVERY,
            "database_engine": settings.DATABASES["default"]["ENGINE"].rsplit(".", 1)[-1],
            "release": settings.RELEASE,
            "allowed_hosts": settings.ALLOWED_HOSTS,
        }
    return JsonResponse(status, status=code)


def report_link(request):
    """Public abuse report endpoint. Accepts form posts and fetch requests."""
    if request.method == "GET":
        return report_form(request)
    if request.method != "POST":
        return _render_error(request, 405)

    wants_json = (
        request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or "application/json" in request.headers.get("Accept", "")
    )
    limit = check_rate_limit("report", rate_identity(request), settings.RATE_LIMITS["report"])
    if not limit.allowed:
        message = "Too many reports from this network. Please try again later."
        if wants_json:
            return JsonResponse({"success": False, "message": message, "errors": {}}, status=429)
        return render(request, "errors/429.html", {"message": message}, status=429)

    reason = (request.POST.get("reason") or "").strip()
    message = (request.POST.get("message") or "").strip()[:2000]
    alias = (request.POST.get("alias") or "").strip()
    email = (request.POST.get("email") or "").strip()[:254]

    from apps.links.models import ShortLink

    link = ShortLink.objects.filter(alias=alias).first() if alias else None
    valid_reasons = {choice[0] for choice in ReportedLink.REASON_CHOICES}

    if link is None:
        error = "We couldn't find that link. Please check the short address and try again."
        if wants_json:
            return JsonResponse({"success": False, "message": error, "errors": {"alias": [error]}}, status=404)
        return render(
            request,
            "public/report.html",
            {
                "link": None,
                "error": error,
                "reasons": ReportedLink.REASON_CHOICES,
                "page_title": "Report a link — Linkvora",
                "body_class": "page-public",
            },
            status=404,
        )

    if reason not in valid_reasons:
        error = "Please choose a reason for the report."
        if wants_json:
            return JsonResponse({"success": False, "message": error, "errors": {"reason": [error]}}, status=400)
        return render(
            request,
            "public/report.html",
            {
                "link": link,
                "reasons": ReportedLink.REASON_CHOICES,
                "error": error,
                "page_title": "Report a link — Linkvora",
                "body_class": "page-public",
            },
            status=400,
        )

    report = ReportedLink.objects.create(
        link=link,
        reporter=request.user if request.user.is_authenticated else None,
        reporter_email=email,
        reason=reason,
        message=message,
    )
    _notify_report(report)
    success = "Thank you. Our trust and safety team will review this link."
    if wants_json:
        return JsonResponse({"success": True, "message": success, "data": {}})
    return render(
        request,
        "public/report.html",
        {
            "link": link,
            "success": success,
            "page_title": "Report a link — Linkvora",
            "body_class": "page-public",
        },
    )


def _notify_report(report) -> None:
    """Email the trust-and-safety inbox about a new abuse report."""
    recipient = settings.REPORT_NOTIFICATION_EMAIL
    if not settings.EMAIL_CONFIGURED or not recipient:
        return
    try:
        link = report.link
        base = settings.CANONICAL_URL
        admin_path = reverse("core:admin_reports")
        send_email(
            "report",
            recipient,
            subject=f"Abuse report: /{link.alias}/",
            context={
                "alias": link.alias,
                "short_url": link.public_url,
                "destination": link.original_url,
                "reason_label": report.get_reason_display(),
                "reported_at": timezone.localtime(report.created_at).strftime("%d %b %Y, %H:%M %Z")
                if getattr(report, "created_at", None)
                else timezone.localtime().strftime("%d %b %Y, %H:%M %Z"),
                "reporter_email": report.reporter_email,
                "report_message": report.message,
                "admin_url": f"{base}{admin_path}" if base else admin_path,
                "preheader": f"New report for /{link.alias}/ — {report.get_reason_display()}.",
            },
            reply_to=report.reporter_email or None,
        )
    except Exception:  # a failed notification must not lose the report
        logger.exception("Failed to send abuse report notification")


def report_form(request):
    alias = (request.GET.get("alias") or "").strip()
    from apps.links.models import ShortLink

    link = ShortLink.objects.filter(alias=alias).first() if alias else None
    return render(
        request,
        "public/report.html",
        {
            "link": link,
            "reasons": ReportedLink.REASON_CHOICES,
            "page_title": "Report a link — Linkvora",
            "meta_description": "Report a short link that is used for phishing, malware, spam or impersonation.",
            "body_class": "page-public",
        },
    )


# ---------------------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------------------
ERROR_COPY = {
    400: (
        "Bad request",
        "We couldn't process that request. Check the details and try again.",
    ),
    405: (
        "Method not allowed",
        "That action isn't available from this page. Go back and try again.",
    ),
    403: (
        "Access denied",
        "You don't have permission to view this page. If you think this is a mistake, sign in with another account.",
    ),
    404: (
        "Page not found",
        "The page you're looking for doesn't exist, or the link may have been removed.",
    ),
    429: (
        "Slow down",
        "You're making requests a little too quickly. Wait a moment, then try again.",
    ),
    500: (
        "Something went wrong",
        "An unexpected error occurred on our side. We've logged it — please try again shortly.",
    ),
}


def _render_error(request, status: int, message: str | None = None, template: str | None = None):
    heading, description = ERROR_COPY.get(status, ERROR_COPY[500])
    return render(
        request,
        template or f"errors/{status}.html",
        {
            "status_code": status,
            "heading": heading,
            "description": message or description,
            "page_title": f"{heading} — Linkvora",
            "body_class": "page-error",
        },
        status=status,
    )


def error_400(request, exception=None):
    return _render_error(request, 400)


def error_403(request, exception=None):
    return _render_error(request, 403)


def error_404(request, exception=None):
    return _render_error(request, 404)


def error_429(request, exception=None):
    return _render_error(request, 429)


def error_500(request):
    return _render_error(request, 500)
