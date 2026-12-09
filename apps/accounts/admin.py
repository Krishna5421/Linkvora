from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "full_name", "is_staff", "is_active", "date_joined")
    list_filter = ("is_staff", "is_superuser", "is_active", "email_verified", "theme_preference")
    search_fields = ("username", "email", "full_name")
    ordering = ("-date_joined",)
    fieldsets = BaseUserAdmin.fieldsets + (
        (
            "Linkvora",
            {
                "fields": (
                    "full_name",
                    "theme_preference",
                    "animations_enabled",
                    "email_verified",
                    "email_verified_at",
                    "last_seen_at",
                )
            },
        ),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("Linkvora", {"fields": ("email", "full_name")}),
    )
