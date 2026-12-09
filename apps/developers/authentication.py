"""API key authentication for Linkvora's public API."""

import hashlib
import secrets

from django.utils import timezone
from rest_framework import authentication, exceptions

from .models import APIKey

KEY_PREFIX = "lv_"


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Return (raw_key, prefix, hashed_key). The raw key is shown exactly once."""
    raw = KEY_PREFIX + secrets.token_urlsafe(32)
    prefix = raw[:14]
    return raw, prefix, hash_key(raw)


class APIKeyAuthentication(authentication.BaseAuthentication):
    """Authenticate ``Authorization: Bearer lv_...`` or ``X-API-Key`` headers."""

    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        raw_key = ""
        if header.lower().startswith("bearer "):
            raw_key = header[7:].strip()
        elif request.headers.get("X-API-Key"):
            raw_key = request.headers.get("X-API-Key", "").strip()

        if not raw_key:
            return None
        if not raw_key.startswith(KEY_PREFIX):
            raise exceptions.AuthenticationFailed("That API key isn't valid.")

        prefix = raw_key[:14]
        record = (
            APIKey.objects.select_related("user")
            .filter(prefix=prefix, is_active=True)
            .first()
        )
        if record is None or not secrets.compare_digest(record.hashed_key, hash_key(raw_key)):
            raise exceptions.AuthenticationFailed("That API key is invalid or has been revoked.")
        if not record.user.is_active:
            raise exceptions.AuthenticationFailed("This account is inactive.")

        APIKey.objects.filter(pk=record.pk).update(
            request_count=record.request_count + 1, last_used_at=timezone.now()
        )
        return (record.user, record)
