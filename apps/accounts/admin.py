"""Minimal account management for the owner.

Passwords, OTP values, tokens and private profile details are intentionally not
shown in the admin. Accounts can be searched, filtered and activated or
deactivated, but not added or deleted here.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils import timezone

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = (
        "username",
        "email",
        "date_joined",
        "last_login",
        "is_active",
        "email_verified",
    )
    list_filter = ("is_active", "email_verified")
    search_fields = ("username", "email")
    ordering = ("-date_joined",)
    list_per_page = 50
    actions = ("activate_accounts", "deactivate_accounts")
    readonly_fields = (
        "username",
        "email",
        "date_joined",
        "last_login",
        "email_verified_at",
    )
    fieldsets = (
        (None, {"fields": ("username", "email")}),
        ("Account status", {"fields": ("is_active", "email_verified", "email_verified_at")}),
        ("Dates", {"fields": ("date_joined", "last_login")}),
        ("Access", {"fields": ("is_staff", "is_superuser", "groups")}),
    )
    filter_horizontal = ("groups",)

    def get_queryset(self, request):
        return super().get_queryset(request).only(
            "id",
            "username",
            "email",
            "date_joined",
            "last_login",
            "is_active",
            "email_verified",
            "email_verified_at",
            "is_staff",
            "is_superuser",
        )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if change and obj.pk == request.user.pk:
            # An owner cannot lock themselves out of the admin.
            obj.is_active = True
            obj.is_staff = True
            obj.is_superuser = True
        if obj.email_verified:
            if not obj.email_verified_at:
                obj.email_verified_at = timezone.now()
        else:
            obj.email_verified_at = None
        super().save_model(request, obj, form, change)

    def _set_active(self, request, queryset, active):
        changed = 0
        for account in queryset:
            if account.is_active == active:
                continue
            account.is_active = active
            account.save(update_fields=["is_active"])
            self.log_change(
                request, account, "Activated account" if active else "Deactivated account"
            )
            changed += 1
        verb = "activated" if active else "deactivated"
        self.message_user(request, f"{changed} account(s) {verb}.")

    @admin.action(description="Activate selected accounts")
    def activate_accounts(self, request, queryset):
        self._set_active(request, queryset.filter(is_superuser=False), True)

    @admin.action(description="Deactivate selected accounts")
    def deactivate_accounts(self, request, queryset):
        protected = queryset.filter(is_superuser=True) | queryset.filter(pk=request.user.pk)
        queryset = queryset.exclude(pk__in=protected.values_list("pk", flat=True))
        self._set_active(request, queryset, False)
