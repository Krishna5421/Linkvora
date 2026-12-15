"""Linkvora custom user model."""

from django.conf import settings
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
    # A requested email change lives here until its OTP is verified. The
    # primary ``email`` stays usable for login the whole time.
    pending_email = models.EmailField(null=True, blank=True, default=None, unique=True)
    pending_email_requested_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ("-date_joined",)

    def __str__(self) -> str:
        return f"@{self.username}"

    @property
    def has_pending_email(self) -> bool:
        return bool(self.pending_email)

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


class EmailOTP(models.Model):
    """One hashed, short-lived email code. Plain codes are never stored."""

    PURPOSE_REGISTER = "register"
    PURPOSE_EMAIL_CHANGE = "email_change"
    PURPOSE_CHOICES = (
        (PURPOSE_REGISTER, "Account verification"),
        (PURPOSE_EMAIL_CHANGE, "Email change"),
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="email_otps"
    )
    purpose = models.CharField(
        max_length=20, choices=PURPOSE_CHOICES, default=PURPOSE_REGISTER
    )
    # The inbox that received this code. For an email change this is the new
    # address, not the still-active primary address.
    email = models.EmailField()
    code_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "purpose", "consumed_at"])]

    def __str__(self) -> str:
        return f"{self.get_purpose_display()} for user {self.user_id}"

    @property
    def is_expired(self) -> bool:
        return self.expires_at <= timezone.now()

    @property
    def is_active(self) -> bool:
        return self.consumed_at is None and not self.is_expired
