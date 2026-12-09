"""Click events powering all analytics."""

from django.db import models
from django.utils import timezone


class ClickEvent(models.Model):
    link = models.ForeignKey(
        "links.ShortLink", on_delete=models.CASCADE, related_name="clicks"
    )
    clicked_at = models.DateTimeField(default=timezone.now, db_index=True)
    referrer = models.CharField(max_length=120, default="Direct")
    device = models.CharField(max_length=16, default="unknown")
    os = models.CharField(max_length=24, default="unknown")
    browser = models.CharField(max_length=24, default="unknown", db_index=True)
    is_bot = models.BooleanField(default=False, db_index=True)
    visitor_hash = models.CharField(max_length=32, blank=True, db_index=True)

    class Meta:
        ordering = ("-clicked_at",)
        indexes = [
            models.Index(fields=["link", "-clicked_at"]),
            models.Index(fields=["link", "visitor_hash"]),
            models.Index(fields=["link", "device"]),
            models.Index(fields=["link", "referrer"]),
        ]

    def __str__(self) -> str:
        return f"click {self.pk} on {self.link.alias}"
