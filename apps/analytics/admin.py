from django.contrib import admin

from .models import ClickEvent


@admin.register(ClickEvent)
class ClickEventAdmin(admin.ModelAdmin):
    list_display = ("link", "clicked_at", "device", "browser", "referrer", "is_bot")
    list_filter = ("is_bot", "device", "browser")
    search_fields = ("link__alias", "referrer")
    date_hierarchy = "clicked_at"
    raw_id_fields = ("link",)
