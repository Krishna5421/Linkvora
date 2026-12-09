"""Saved QR codes."""

from django.conf import settings
from django.db import models


class QRCode(models.Model):
    ERROR_LEVELS = [("L", "Low (7%)"), ("M", "Medium (15%)"), ("Q", "Quartile (25%)"), ("H", "High (30%)")]
    OWNER_TYPE_CHOICES = [("user", "Account"), ("guest", "Guest")]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="qr_codes",
    )
    guest_session = models.ForeignKey(
        "core.GuestSession",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="qr_codes",
    )
    link = models.ForeignKey(
        "links.ShortLink",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="qr_codes",
    )
    name = models.CharField(max_length=120, default="QR code")
    target_url = models.TextField()
    fg_color = models.CharField(max_length=7, default="#080D19")
    bg_color = models.CharField(max_length=7, default="#FFFFFF")
    size = models.PositiveSmallIntegerField(default=360)
    error_correction = models.CharField(max_length=1, choices=ERROR_LEVELS, default="M")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["owner", "-created_at"])]

    def __str__(self) -> str:
        return self.name
