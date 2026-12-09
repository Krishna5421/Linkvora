"""In-app notifications and delivery preferences."""

from django.conf import settings
from django.db import models


class Notification(models.Model):
    KIND_CHOICES = [
        ("first_click", "First click"),
        ("expiry_soon", "Expiration approaching"),
        ("expired", "Link expired"),
        ("campaign", "Campaign activity"),
        ("api_key", "API key"),
        ("webhook_failure", "Webhook delivery failure"),
        ("security", "Account security"),
        ("system", "System"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    kind = models.CharField(max_length=24, choices=KIND_CHOICES, default="system")
    title = models.CharField(max_length=160)
    message = models.CharField(max_length=400, blank=True)
    url = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "is_read", "-created_at"])]

    def __str__(self) -> str:
        return self.title


class NotificationPreference(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_prefs"
    )
    inapp_enabled = models.BooleanField(default=True)
    email_enabled = models.BooleanField(default=False)
    click_alerts = models.BooleanField(default=True)
    expiry_alerts = models.BooleanField(default=True)
    campaign_alerts = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"preferences for {self.user}"
