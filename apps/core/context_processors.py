"""Template context shared by every page."""

import datetime

from django.conf import settings


def site(request):
    user = getattr(request, "user", None)
    is_authed = bool(user and user.is_authenticated)

    theme = "dark"
    if is_authed:
        theme = user.theme_preference or "dark"
    else:
        theme = request.COOKIES.get("lv_theme", "dark")
        if theme not in {"dark", "light", "system"}:
            theme = "dark"

    unread = 0
    if is_authed:
        try:
            from apps.notifications.models import Notification

            unread = Notification.objects.filter(user=user, is_read=False).count()
        except Exception:  # never break rendering because of a stats query
            unread = 0

    return {
        "site_name": settings.SITE_NAME,
        "site_url": settings.SITE_URL,
        "canonical_url": settings.CANONICAL_URL,
        "site_tagline": settings.SITE_TAGLINE,
        "theme_preference": theme,
        "unread_notifications": unread,
        "is_authed": is_authed,
        "support_email": (settings.SUPPORT_EMAIL or "").strip(),
        "email_configured": settings.EMAIL_CONFIGURED,
        "current_path": request.path,
        "debug": settings.DEBUG,
        "year": datetime.date.today().year,
    }
