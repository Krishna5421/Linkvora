"""Public link-in-bio pages."""

from django.conf import settings
from django.db import models


class BioPage(models.Model):
    THEMES = [
        ("aurora", "Aurora (violet)"),
        ("midnight", "Midnight (navy)"),
        ("sunset", "Sunset (coral)"),
        ("mint", "Mint (teal)"),
        ("mono", "Mono (neutral)"),
    ]
    BUTTON_STYLES = [
        ("solid", "Solid"),
        ("soft", "Soft"),
        ("outline", "Outline"),
    ]

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bio_page"
    )
    title = models.CharField(max_length=80, blank=True)
    bio = models.CharField(max_length=280, blank=True)
    theme = models.CharField(max_length=16, choices=THEMES, default="aurora")
    button_style = models.CharField(max_length=10, choices=BUTTON_STYLES, default="solid")
    is_published = models.BooleanField(default=True)
    show_branding = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"@{self.owner.username}"

    @property
    def public_path(self) -> str:
        return f"/@{self.owner.username}/"


class BioLink(models.Model):
    page = models.ForeignKey(BioPage, on_delete=models.CASCADE, related_name="links")
    label = models.CharField(max_length=80)
    url = models.TextField()
    position = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    clicks = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("position", "id")
        indexes = [models.Index(fields=["page", "position"])]

    def __str__(self) -> str:
        return self.label
