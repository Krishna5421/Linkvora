"""Shared infrastructure models: guest sessions, activity, audit log, abuse reports."""

import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone


def new_token() -> str:
    return secrets.token_urlsafe(24)


class GuestSession(models.Model):
    """Anonymous visitor record that owns links created without an account.

    The Django session key plus a random ownership token are both required to
    prove ownership of guest links, so links can be migrated to an account at
    registration without trusting client supplied ids.
    """

    key = models.CharField(max_length=64, unique=True)
    token = models.CharField(max_length=64, unique=True, default=new_token)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)
    converted_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="converted_guest_sessions",
    )

    class Meta:
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"guest {self.key[:10]}…"

    def touch(self) -> None:
        GuestSession.objects.filter(pk=self.pk).update(last_seen_at=timezone.now())


class Activity(models.Model):
    """User-facing activity feed (dashboard "recent activity")."""

    LINK_CREATED = "link_created"
    LINK_UPDATED = "link_updated"
    LINK_CLICKED = "link_clicked"
    LINK_EXPIRED = "link_expired"
    LINK_DELETED = "link_deleted"
    QR_CREATED = "qr_created"
    CAMPAIGN_CREATED = "campaign_created"
    FOLDER_CREATED = "folder_created"
    BIO_UPDATED = "bio_updated"
    API_KEY_CREATED = "api_key_created"
    WEBHOOK_FAILED = "webhook_failed"
    SECURITY = "security"

    KINDS = [
        (LINK_CREATED, "Link created"),
        (LINK_UPDATED, "Link updated"),
        (LINK_CLICKED, "Link clicked"),
        (LINK_EXPIRED, "Link expired"),
        (LINK_DELETED, "Link deleted"),
        (QR_CREATED, "QR code generated"),
        (CAMPAIGN_CREATED, "Campaign created"),
        (FOLDER_CREATED, "Folder created"),
        (BIO_UPDATED, "Bio page updated"),
        (API_KEY_CREATED, "API key created"),
        (WEBHOOK_FAILED, "Webhook delivery failed"),
        (SECURITY, "Security event"),
    ]

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="activities",
    )
    kind = models.CharField(max_length=32, choices=KINDS)
    title = models.CharField(max_length=180)
    detail = models.CharField(max_length=300, blank=True)
    url = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["actor", "-created_at"])]
        verbose_name_plural = "activities"

    def __str__(self) -> str:
        return f"{self.kind}: {self.title}"


class AuditLog(models.Model):
    """Administrative audit trail — staff actions and sensitive events."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_entries",
    )
    action = models.CharField(max_length=80)
    object_type = models.CharField(max_length=60, blank=True)
    object_id = models.CharField(max_length=60, blank=True)
    detail = models.TextField(blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["action", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.action} by {self.actor or 'system'}"


class ReportedLink(models.Model):
    REASON_CHOICES = [
        ("phishing", "Phishing or credential theft"),
        ("malware", "Malware or malicious download"),
        ("spam", "Spam or unsolicited advertising"),
        ("impersonation", "Impersonation of a person or brand"),
        ("other", "Something else"),
    ]
    STATUS_CHOICES = [
        ("new", "New"),
        ("reviewing", "Reviewing"),
        ("resolved", "Resolved"),
        ("dismissed", "Dismissed"),
    ]

    link = models.ForeignKey(
        "links.ShortLink", on_delete=models.CASCADE, related_name="reports"
    )
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reports_made",
    )
    reporter_email = models.EmailField(blank=True)
    reason = models.CharField(max_length=24, choices=REASON_CHOICES)
    message = models.TextField(blank=True, max_length=2000)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="new", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reports_reviewed",
    )
    resolution_note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["status", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.get_reason_display()} → {self.link.alias}"
