"""Bio page manager and public pages."""

from urllib.parse import urlsplit

from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from apps.core.utils import client_ip
from apps.core.ratelimit import check_rate_limit

from .models import BioLink, BioPage


@login_required
@ensure_csrf_cookie
@require_GET
def manager(request):
    page, _ = BioPage.objects.get_or_create(
        owner=request.user, defaults={"title": request.user.display_name, "bio": ""}
    )
    links = page.links.all()
    total_clicks = sum(link.clicks for link in links)
    return render(
        request,
        "biopages/manager.html",
        {
            "page_obj": page,
            "links": links,
            "themes": BioPage.THEMES,
            "button_styles": BioPage.BUTTON_STYLES,
            "total_clicks": total_clicks,
            "public_url": request.build_absolute_uri(page.public_path),
            "nav": "bio",
            "page_title": "Link-in-bio — Linkvora",
        },
    )


@require_GET
@xframe_options_sameorigin
def public_page(request, username):
    page = (
        BioPage.objects.select_related("owner")
        .filter(owner__username__iexact=username)
        .first()
    )
    if page is None or not page.is_published:
        return render(
            request,
            "errors/404.html",
            {
                "status_code": 404,
                "heading": "Profile not found",
                "description": "This link-in-bio page doesn't exist or hasn't been published yet.",
                "page_title": "Profile not found — Linkvora",
                "body_class": "page-error",
            },
            status=404,
        )

    return render(
        request,
        "biopages/public.html",
        {
            "bio_page": page,
            "links": [link for link in page.links.all() if link.is_active],
            "page_title": f"{page.title or page.owner.display_name} — Linkvora",
            "meta_description": page.bio or f"Links from @{page.owner.username} on Linkvora.",
            "body_class": f"page-bio bio-theme-{page.theme}",
            "profile_url": request.build_absolute_uri(page.public_path),
        },
    )


def bio_click(request, link_id):
    link = get_object_or_404(BioLink.objects.select_related("page"), pk=link_id, is_active=True)
    if not link.page.is_published:
        return redirect("/")

    limit = check_rate_limit("bio_click", f"ip:{client_ip(request)}", 120)
    if limit.allowed:
        BioLink.objects.filter(pk=link.pk).update(clicks=F("clicks") + 1)

    scheme = urlsplit(link.url).scheme.lower()
    if scheme not in {"http", "https"}:
        return redirect("/")

    response = HttpResponseRedirect(link.url)
    response["Cache-Control"] = "no-store"
    response["X-Robots-Tag"] = "noindex"
    return response
