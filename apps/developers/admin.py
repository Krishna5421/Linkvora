from django.contrib import admin

from .models import APIKey, Webhook, WebhookDelivery


@admin.register(APIKey)
class APIKeyAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "prefix", "is_active", "request_count", "last_used_at", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "prefix", "user__username")
    readonly_fields = ("prefix", "hashed_key", "request_count", "last_used_at")


@admin.register(Webhook)
class WebhookAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "url", "is_active", "failure_count", "last_triggered_at")
    list_filter = ("is_active",)
    search_fields = ("name", "url", "user__username")
    readonly_fields = ("secret",)


@admin.register(WebhookDelivery)
class WebhookDeliveryAdmin(admin.ModelAdmin):
    list_display = ("webhook", "event", "success", "status_code", "attempt", "created_at")
    list_filter = ("success", "event")
    search_fields = ("webhook__name",)
    readonly_fields = ("payload",)
