from django.contrib import admin

from .models import Campaign


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "status", "start_date", "end_date", "created_at")
    list_filter = ("status",)
    search_fields = ("name", "owner__username")
    raw_id_fields = ("owner",)
