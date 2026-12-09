from django.contrib import admin

from .models import Activity, AuditLog, GuestSession, ReportedLink


@admin.register(GuestSession)
class GuestSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "key", "created_at", "last_seen_at", "converted_to")
    search_fields = ("key",)
    readonly_fields = ("key", "token", "created_at", "last_seen_at")


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ("kind", "title", "actor", "created_at")
    list_filter = ("kind",)
    search_fields = ("title", "detail")
    date_hierarchy = "created_at"


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("action", "actor", "object_type", "object_id", "ip", "created_at")
    list_filter = ("action",)
    search_fields = ("action", "detail", "object_id")
    date_hierarchy = "created_at"
    readonly_fields = ("actor", "action", "object_type", "object_id", "detail", "ip", "created_at")


@admin.register(ReportedLink)
class ReportedLinkAdmin(admin.ModelAdmin):
    list_display = ("link", "reason", "status", "reporter", "created_at")
    list_filter = ("reason", "status")
    search_fields = ("link__alias", "message")
    autocomplete_fields = ("link",)
