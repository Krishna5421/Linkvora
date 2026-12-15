"""Root URL configuration for Linkvora."""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from apps.core import views as core_views

urlpatterns = [
    # Public + dashboard pages
    path("", include("apps.core.urls")),
    path("", include("apps.accounts.urls")),
    path("", include("apps.links.urls")),
    path("", include("apps.folders.urls")),
    path("", include("apps.campaigns.urls")),
    path("", include("apps.analytics.urls")),
    path("", include("apps.qrcodes.urls")),
    path("", include("apps.utm.urls")),
    path("", include("apps.biopages.urls")),
    path("", include("apps.notifications.urls")),
    # JSON API
    path("api/", include("apps.links.api_urls")),
    path("api/", include("apps.folders.api_urls")),
    path("api/", include("apps.campaigns.api_urls")),
    path("api/", include("apps.analytics.api_urls")),
    path("api/", include("apps.qrcodes.api_urls")),
    path("api/", include("apps.biopages.api_urls")),
    path("api/", include("apps.notifications.api_urls")),
    path("api/", include("apps.accounts.api_urls")),
    # Owner-only Django admin
    path("admin/", admin.site.urls),
    # Old staff panel and path: no private views remain, only a redirect.
    path(
        "admin-panel/<path:rest>",
        RedirectView.as_view(url="/admin/", permanent=False),
    ),
    path("admin-panel/", RedirectView.as_view(url="/admin/", permanent=False)),
    path("django-admin/", RedirectView.as_view(url="/admin/", permanent=False)),
    # Public short-link redirect engine — must stay last (single-segment catch-all)
    path("", include("apps.links.redirect_urls")),
]

handler400 = core_views.error_400
handler403 = core_views.error_403
handler404 = core_views.error_404
handler500 = core_views.error_500
