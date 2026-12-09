from django.contrib import admin

from .models import QRCode


@admin.register(QRCode)
class QRCodeAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "target_url", "size", "error_correction", "created_at")
    list_filter = ("error_correction",)
    search_fields = ("name", "target_url", "owner__username")
    raw_id_fields = ("owner", "guest_session", "link")
