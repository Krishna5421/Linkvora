from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from .helpers import ensure_expiry_notifications
from .models import Notification, NotificationPreference


@login_required
@ensure_csrf_cookie
@require_GET
def index(request):
    ensure_expiry_notifications(request.user)
    queryset = Notification.objects.filter(user=request.user)
    notifications = list(queryset[:100])
    prefs, _ = NotificationPreference.objects.get_or_create(user=request.user)
    return render(
        request,
        "notifications/index.html",
        {
            "notifications": notifications,
            "unread": queryset.filter(is_read=False).count(),
            "prefs": prefs,
            "nav": "notifications",
            "page_title": "Notifications — Linkvora",
        },
    )
