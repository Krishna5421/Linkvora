"""Simple cache-backed rate limiting that works on a single instance or Redis."""

from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache


@dataclass
class RateResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int

    def headers(self) -> dict:
        return {
            "X-RateLimit-Limit": str(self.limit),
            "X-RateLimit-Remaining": str(self.remaining),
            "Retry-After": str(self.retry_after),
        }


def check_rate_limit(bucket: str, identity: str, limit: int | None = None, window: int | None = None) -> RateResult:
    """Fixed-window counter. Returns a result; callers decide how to respond."""
    window = window or settings.RATE_WINDOW_SECONDS
    limit = limit if limit is not None else settings.RATE_LIMITS.get(bucket, 60)
    safe_identity = str(identity or "anonymous")[:120]
    key = f"lv:rl:{bucket}:{safe_identity}"

    try:
        added = cache.add(key, 1, window)
        if added:
            count = 1
        else:
            try:
                count = cache.incr(key)
            except ValueError:
                cache.set(key, 1, window)
                count = 1
    except Exception:  # pragma: no cover - cache outage must not lock users out
        count = 1

    remaining = max(0, limit - count)
    return RateResult(
        allowed=count <= limit,
        limit=limit,
        remaining=remaining,
        retry_after=window,
    )


def rate_identity(request, user=None) -> str:
    if user is not None and getattr(user, "is_authenticated", False):
        return f"user:{user.pk}"
    from .utils import client_ip

    return f"ip:{client_ip(request) or 'unknown'}"
