"""Owner-only Django admin site for Linkvora.

Only active superusers can enter the admin. The admin exposes account
management and aggregate website counts; it never renders user link data.
"""

from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.exceptions import ValidationError


class OwnerAdminAuthenticationForm(AdminAuthenticationForm):
    """Reject staff accounts that are not superusers at the admin login."""

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise ValidationError(
                self.error_messages["invalid_login"],
                code="invalid_login",
                params={"username": self.username_field.verbose_name},
            )


class LinkvoraAdminSite(admin.AdminSite):
    site_header = "Linkvora administration"
    site_title = "Linkvora admin"
    index_title = "Overview"
    login_form = OwnerAdminAuthenticationForm
    enable_nav_sidebar = False

    def has_permission(self, request):
        return bool(request.user.is_active and request.user.is_superuser)

    def index(self, request, extra_context=None):
        extra_context = extra_context or {}
        if self.has_permission(request):
            # Imported lazily so the admin module loads before the app registry
            # is ready. These are seven cheap COUNT(*) queries with no joins.
            from apps.accounts.models import User
            from apps.analytics.models import ClickEvent
            from apps.campaigns.models import Campaign
            from apps.folders.models import Folder
            from apps.links.models import ShortLink

            extra_context["overview"] = {
                "users_total": User.objects.count(),
                "users_active": User.objects.filter(is_active=True).count(),
                "users_inactive": User.objects.filter(is_active=False).count(),
                "links_total": ShortLink.objects.count(),
                "clicks_total": ClickEvent.objects.filter(is_bot=False).count(),
                "folders_total": Folder.objects.count(),
                "campaigns_total": Campaign.objects.count(),
            }
        return super().index(request, extra_context)
