"""Linkvora custom user model."""

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    class Theme(models.TextChoices):
        DARK = "dark", "Dark"
        LIGHT = "light", "Light"
        SYSTEM = "system", "System"

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150, blank=True)
    theme_preference = models.CharField(max_length=10, choices=Theme.choices, default=Theme.DARK)
    animations_enabled = models.BooleanField(default=True)
    email_verified = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ("-date_joined",)

    def __str__(self) -> str:
        return f"@{self.username}"

    @property
    def display_name(self) -> str:
        return self.full_name.strip() or self.username

    @property
    def initials(self) -> str:
        source = self.display_name
        parts = [part for part in source.replace("_", " ").split() if part]
        if not parts:
            return self.username[:2].upper()
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    def touch_last_seen(self) -> None:
        User.objects.filter(pk=self.pk).update(last_seen_at=timezone.now())
