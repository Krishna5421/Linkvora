from django.contrib import admin

from .models import ShortLink


@admin.register(ShortLink)
class ShortLinkAdmin(admin.ModelAdmin):
    list_display = (
        "alias",
        "owner",
        "domain",
        "status",
        "clicks_count",
        "expires_at",
        "created_at",
    )
    list_filter = ("status", "is_custom_alias", "created_at")
    search_fields = ("alias", "original_url", "domain", "owner__username")
    readonly_fields = ("clicks_count", "last_clicked_at", "domain", "created_at", "updated_at")
    raw_id_fields = ("owner", "guest_session", "folder", "campaign")
    date_hierarchy = "created_at"
