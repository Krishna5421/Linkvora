from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from apps.links.models import ShortLink

from .models import Folder


@login_required
@ensure_csrf_cookie
@require_GET
def index(request):
    folders = Folder.objects.filter(owner=request.user).annotate(
        link_count=Count("links", distinct=True),
        clicks=Sum("links__clicks_count"),
    )
    unfiled = ShortLink.objects.filter(owner=request.user, folder__isnull=True).count()
    return render(
        request,
        "folders/index.html",
        {
            "folders": folders,
            "folder_links": sum(f.link_count for f in folders),
            "folder_clicks": sum((f.clicks or 0) for f in folders),
            "unfiled": unfiled,
            "nav": "folders",
            "page_title": "Folders — Linkvora",
        },
    )
