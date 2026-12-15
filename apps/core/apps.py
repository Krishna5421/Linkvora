from django.apps import AppConfig
from django.contrib import admin


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    label = "core"

    def ready(self):
        # Swap the default admin site behaviour in place so every existing
        # registration stays on ``admin.site`` but only superusers can enter.
        from .admin_site import LinkvoraAdminSite

        if not isinstance(admin.site, LinkvoraAdminSite):
            admin.site.__class__ = LinkvoraAdminSite
