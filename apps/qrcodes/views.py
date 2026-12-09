"""QR code manager page."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from apps.links.models import ShortLink

from .models import QRCode
from .services import ERROR_LEVELS


@login_required
@ensure_csrf_cookie
@require_GET
def manager(request):
    codes = QRCode.objects.filter(owner=request.user).select_related("link")
    return render(
        request,
        "tools/qr.html",
        {
            "codes": codes,
            "links": ShortLink.objects.filter(owner=request.user)
            .exclude(status="archived")
            .order_by("-created_at")[:100],
            "error_levels": [("L", "Low"), ("M", "Medium"), ("Q", "Quartile"), ("H", "High")],
            "nav": "qr",
            "page_title": "QR codes — Linkvora",
        },
    )
