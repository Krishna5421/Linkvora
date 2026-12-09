from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from .models import Campaign


@login_required
@ensure_csrf_cookie
@require_GET
def index(request):
    campaigns = Campaign.objects.filter(owner=request.user).annotate(
        link_count=Count("links", distinct=True),
        clicks=Sum("links__clicks_count"),
    )
    top_clicks = max([c.clicks or 0 for c in campaigns], default=0)
    return render(
        request,
        "campaigns/index.html",
        {
            "campaigns": campaigns,
            "campaign_links": sum(c.link_count for c in campaigns),
            "campaign_clicks": sum((c.clicks or 0) for c in campaigns),
            "live_count": sum(1 for c in campaigns if c.is_live),
            "top_clicks": top_clicks or 1,
            "nav": "campaigns",
            "page_title": "Campaigns — Linkvora",
        },
    )
