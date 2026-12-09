"""Core short link model."""

import secrets
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone

from apps.core.utils import generate_alias

from .constants import RESERVED_ALIASES, validate_alias


class ShortLinkQuerySet(models.QuerySet):
    def owned_by(self, user):
        return self.filter(owner=user)

    def active(self):
        return self.filter(status=ShortLink.STATUS_ACTIVE).exclude(
            expires_at__lte=timezone.now()
        )

    def with_relations(self):
        return self.select_related("folder", "campaign", "owner")


class ShortLink(models.Model):
    STATUS_ACTIVE = "active"
    STATUS_DISABLED = "disabled"
    STATUS_ARCHIVED = "archived"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_DISABLED, "Disabled"),
        (STATUS_ARCHIVED, "Archived"),
    ]

    SOURCE_CHOICES = [
        ("web", "Web app"),
        ("guest", "Guest"),
        ("api", "API"),
        ("tool", "Workspace tool"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="links",
    )
    guest_session = models.ForeignKey(
        "core.GuestSession",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="links",
    )
    alias = models.CharField(max_length=40, unique=True, db_index=True)
    is_custom_alias = models.BooleanField(default=False)
    original_url = models.TextField()
    domain = models.CharField(max_length=255, blank=True, db_index=True)
    description = models.CharField(max_length=300, blank=True)
    folder = models.ForeignKey(
        "folders.Folder",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="links",
    )
    campaign = models.ForeignKey(
        "campaigns.Campaign",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="links",
    )
    password_hash = models.CharField(max_length=128, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_ACTIVE, db_index=True)
    clicks_count = models.PositiveIntegerField(default=0)
    last_clicked_at = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=16, choices=SOURCE_CHOICES, default="web")
    expiry_notified_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ShortLinkQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["owner", "-created_at"]),
            models.Index(fields=["status", "expires_at"]),
            models.Index(fields=["guest_session", "-created_at"]),
            models.Index(fields=["campaign"]),
            models.Index(fields=["folder"]),
        ]

    def __str__(self) -> str:
        return f"/{self.alias}/ → {self.original_url[:60]}"

    # -- persistence --------------------------------------------------------
    def save(self, *args, **kwargs):
        if self.alias:
            self.alias = self.alias.strip()
        else:
            self.alias = self._generate_unique_alias()
        try:
            self.domain = (urlsplit(self.original_url).hostname or "")[:255].lower()
        except ValueError:
            self.domain = ""
        super().save(*args, **kwargs)

    @staticmethod
    def _generate_unique_alias() -> str:
        for _ in range(12):
            candidate = generate_alias()
            if not ShortLink.objects.filter(alias=candidate).exists():
                return candidate
        return generate_alias(12)

    # -- state --------------------------------------------------------------
    @property
    def is_expired(self) -> bool:
        return bool(self.expires_at and self.expires_at <= timezone.now())

    @property
    def effective_status(self) -> str:
        if self.status == self.STATUS_ARCHIVED:
            return "archived"
        if self.status == self.STATUS_DISABLED:
            return "disabled"
        if self.is_expired:
            return "expired"
        return "active"

    @property
    def status_label(self) -> str:
        return {
            "active": "Active",
            "expired": "Expired",
            "disabled": "Disabled",
            "archived": "Archived",
        }.get(self.effective_status, "Active")

    @property
    def is_redirectable(self) -> bool:
        return self.effective_status == "active"

    @property
    def has_password(self) -> bool:
        return bool(self.password_hash)

    def set_password(self, raw_password: str) -> None:
        self.password_hash = make_password(raw_password)

    def check_link_password(self, raw_password: str) -> bool:
        if not self.password_hash:
            return True
        return check_password(raw_password or "", self.password_hash)

    @property
    def short_path(self) -> str:
        return f"/{self.alias}/"

    @property
    def public_url(self) -> str:
        base = settings.SITE_URL
        return f"{base}/{self.alias}/" if base else f"/{self.alias}/"

    def archive(self) -> None:
        self.status = self.STATUS_ARCHIVED
        self.archived_at = timezone.now()
        self.save(update_fields=["status", "archived_at", "updated_at"])

    def restore(self) -> None:
        self.status = self.STATUS_ACTIVE
        self.archived_at = None
        self.save(update_fields=["status", "archived_at", "updated_at"])

    def duplicate(self) -> "ShortLink":
        clone = ShortLink.objects.create(
            owner=self.owner,
            original_url=self.original_url,
            description=(f"{self.description} (copy)" if self.description else "")[:300],
            folder=self.folder,
            campaign=self.campaign,
            expires_at=self.expires_at,
            password_hash=self.password_hash,
            status=self.STATUS_ACTIVE,
            source=self.source,
        )
        return clone

    def clean_alias(self, alias: str) -> str | None:
        error = validate_alias(alias)
        if error:
            return error
        if alias.lower() in RESERVED_ALIASES:
            return "That alias is reserved. Please choose another one."
        if ShortLink.objects.filter(alias__iexact=alias).exclude(pk=self.pk).exists():
            return "This alias is already taken. Try another one."
        return None
