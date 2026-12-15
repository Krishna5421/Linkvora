"""Shared helpers: URL validation, alias generation, user agent parsing, analytics hashing."""

import hashlib
import ipaddress
import re
import secrets
import string
from urllib.parse import urlsplit, urlunsplit

from django.conf import settings
from django.utils import timezone

ALIAS_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9_-]{2,38}[A-Za-z0-9])?$")
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
BASE62 = string.digits + string.ascii_lowercase + string.ascii_uppercase

BOT_RE = re.compile(
    r"(bot|crawler|spider|slurp|preview|curl/|wget|python-requests|python-urllib|"
    r"httpclient|headless|phantomjs|facebookexternalhit|slackbot|discordbot|"
    r"telegrambot|whatsapp|linkedinbot|twitterbot|googlebot|bingbot|yandex|"
    r"baiduspider|duckduckbot|semrush|ahrefs|mj12|uptime|pingdom|monitor|"
    r"lighthouse|pagespeed|feedfetcher|embedly|quora link preview)",
    re.IGNORECASE,
)
PRIVATE_SUFFIXES = (".local", ".localhost", ".internal", ".home", ".lan", ".test")
PUBLIC_FALLBACK_ORIGIN = "https://linkvoraurl.vercel.app"
LOCAL_ORIGIN_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "testserver"}


class UrlError(ValueError):
    """Raised when a destination URL is not acceptable."""


def _blocked_host(host: str) -> bool:
    host = (host or "").strip("[]").lower().rstrip(".")
    if not host:
        return True
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1", "169.254.169.254"}:
        return True
    if host.endswith(PRIVATE_SUFFIXES):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def normalize_url(raw: str, *, block_private: bool = True) -> str:
    """Validate and normalise a destination URL.

    Only http/https are accepted. Credentials in the URL, control characters and
    private network targets are rejected.
    """
    if raw is None:
        raise UrlError("Please enter a URL to shorten.")
    if not isinstance(raw, str):
        raise UrlError("Please enter a valid URL.")

    candidate = raw.strip()
    if not candidate:
        raise UrlError("Please enter a URL to shorten.")
    if len(candidate) > settings.MAX_LINK_DESTINATIONS:
        raise UrlError(
            f"That URL is too long. Please keep it under "
            f"{settings.MAX_LINK_DESTINATIONS} characters."
        )
    if any(ch in candidate for ch in ("\n", "\r", "\t", "\x00")):
        raise UrlError("That URL contains characters we cannot process.")
    if re.search(r"[\s]", candidate):
        raise UrlError("A URL cannot contain spaces. Please check the address.")

    if "://" not in candidate:
        candidate = f"https://{candidate}"

    try:
        parsed = urlsplit(candidate)
    except ValueError as exc:
        raise UrlError("That does not look like a valid URL.") from exc

    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise UrlError("Only http:// and https:// links can be shortened.")
    if parsed.username or parsed.password:
        raise UrlError("URLs containing a username or password are not supported.")

    host = parsed.hostname
    if not host:
        raise UrlError("That URL is missing a website address.")
    if block_private and _blocked_host(host):
        raise UrlError(
            "Links to local or private network addresses are not allowed on Linkvora."
        )
    if "." not in host and not re.match(r"^[0-9a-fA-F:]+$", host):
        raise UrlError("That URL is missing a valid domain name.")

    try:
        port = parsed.port
    except ValueError as exc:
        raise UrlError("That URL has an invalid port number.") from exc

    netloc = host.lower()
    if ":" in netloc and not netloc.startswith("["):
        netloc = f"[{netloc}]"
    if port and not (
        (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
    ):
        netloc = f"{netloc}:{port}"

    path = parsed.path or "/"
    normalized = urlunsplit((scheme, netloc, path, parsed.query, parsed.fragment))
    if len(normalized) > settings.MAX_LINK_DESTINATIONS:
        raise UrlError("That URL is too long after normalisation.")
    return normalized


def generate_alias(length: int | None = None) -> str:
    length = length or settings.LINK_ALIAS_LENGTH
    return "".join(secrets.choice(BASE62) for _ in range(length))


def unique_alias_exists(alias: str) -> bool:
    from apps.links.models import ShortLink

    return ShortLink.objects.filter(alias=alias).exists()


def client_ip(request) -> str | None:
    if request is None:
        return None
    # Vercel's edge sets X-Real-IP to the connecting client and keeps it out of
    # the client's reach; X-Forwarded-For is a client-writable header, so it is
    # only a fallback (rate limits and analytics use this value).
    real_ip = (request.META.get("HTTP_X_REAL_IP") or "").strip()
    if real_ip:
        return real_ip
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        candidate = forwarded.split(",")[0].strip()
        if candidate:
            return candidate
    return request.META.get("REMOTE_ADDR") or None


def parse_user_agent(ua: str | None) -> dict:
    """Lightweight, dependency-free user agent classification."""
    ua = (ua or "").strip()
    if not ua:
        return {"device": "unknown", "os": "unknown", "browser": "unknown", "is_bot": True}

    low = ua.lower()
    is_bot = bool(BOT_RE.search(ua))

    if re.search(r"ipad|tablet|kindle|silk|playbook", low) or (
        "android" in low and "mobile" not in low
    ):
        device = "tablet"
    elif re.search(r"mobi|iphone|ipod|android|blackberry|windows phone", low):
        device = "mobile"
    elif re.search(r"windows|macintosh|linux|x11|cros", low):
        device = "desktop"
    else:
        device = "unknown"

    if "windows" in low:
        os_name = "Windows"
    elif re.search(r"iphone|ipad|ipod", low):
        os_name = "iOS"
    elif "android" in low:
        os_name = "Android"
    elif "mac os x" in low or "macintosh" in low:
        os_name = "macOS"
    elif "cros" in low:
        os_name = "ChromeOS"
    elif "linux" in low:
        os_name = "Linux"
    else:
        os_name = "Other"

    if is_bot and "googlebot" in low:
        browser = "Googlebot"
    elif "edg/" in low or "edge/" in low:
        browser = "Edge"
    elif "opr/" in low or "opera" in low:
        browser = "Opera"
    elif "chrome/" in low or "crios" in low:
        browser = "Chrome"
    elif "firefox/" in low or "fxios" in low:
        browser = "Firefox"
    elif "safari/" in low:
        browser = "Safari"
    else:
        browser = "Other"

    return {"device": device, "os": os_name, "browser": browser, "is_bot": is_bot}


def referrer_label(request) -> str:
    """Return a human friendly referrer source for a click."""
    if request is None:
        return "Direct"
    referer = request.META.get("HTTP_REFERER", "")
    if not referer:
        return "Direct"
    try:
        host = urlsplit(referer).hostname or ""
    except ValueError:
        return "Direct"
    if not host:
        return "Direct"
    host = host.lower()
    if host in set(settings.ALLOWED_HOSTS) or host.endswith("linkvora.app"):
        return "Direct"
    if host.startswith("www."):
        host = host[4:]
    return host[:120]


def visitor_hash(request) -> str:
    """Salted, non-reversible visitor pseudonym used for unique estimates.

    Linkvora never stores raw IP addresses with click events. The hash combines a
    server secret with the IP + user agent, so the same browser produces a stable
    pseudonym without exposing either value.
    """
    ip = client_ip(request) or "unknown"
    ua = ""
    if request is not None:
        ua = request.META.get("HTTP_USER_AGENT", "")
    digest = hashlib.sha256(
        f"{settings.SECRET_KEY}|{ip}|{ua}".encode("utf-8", "ignore")
    ).hexdigest()
    return digest[:32]


def record_activity(actor, kind: str, title: str, detail: str = "", url: str = "") -> None:
    from .models import Activity

    if actor is None:
        return
    try:
        Activity.objects.create(
            actor=actor, kind=kind, title=title[:180], detail=detail[:300], url=url[:300]
        )
    except Exception:  # pragma: no cover - activity must never break a request
        pass


def log_audit(actor, action: str, obj=None, detail: str = "", request=None) -> None:
    from .models import AuditLog

    try:
        AuditLog.objects.create(
            actor=actor if getattr(actor, "is_authenticated", False) else None,
            action=action[:80],
            object_type=type(obj).__name__ if obj is not None else "",
            object_id=str(getattr(obj, "pk", ""))[:60],
            detail=detail[:2000],
            ip=client_ip(request),
        )
    except Exception:  # pragma: no cover
        pass


def is_local_origin_host(host: str) -> bool:
    """True for loopback, private and local-only hostnames/IPs."""
    host = (host or "").strip("[]").lower().rstrip(".")
    if not host or host in LOCAL_ORIGIN_HOSTS:
        return True
    if host.endswith((".localhost", ".local", ".internal", ".home", ".lan")):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return not ip.is_global


def clean_public_origin(value: str) -> str:
    """Return a safe HTTPS public origin, or empty for local/invalid input."""
    raw = (value or "").strip().rstrip("/")
    if not raw:
        return ""
    try:
        parsed = urlsplit(raw)
        host = (parsed.hostname or "").strip("[]").lower().rstrip(".")
        port = parsed.port
    except ValueError:
        return ""
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or not host or parsed.username or parsed.password:
        return ""
    if is_local_origin_host(host):
        return ""
    netloc = f"[{host}]" if ":" in host else host
    if port and not (
        (scheme == "https" and port == 443) or (scheme == "http" and port == 80)
    ):
        netloc = f"{netloc}:{port}"
    return f"https://{netloc}"


def public_origin(request=None) -> str:
    """Canonical HTTPS origin for links and QR codes.

    Configured SITE_URL wins when it is a public host. Loopback, local or
    malformed values are skipped so localhost can never reach a scanned QR.
    """
    candidates = [getattr(settings, "SITE_URL", ""), getattr(settings, "CANONICAL_URL", "")]
    if request is not None:
        try:
            candidates.append(request.build_absolute_uri("/"))
        except Exception:
            pass
    candidates.append(getattr(settings, "DEFAULT_PUBLIC_URL", PUBLIC_FALLBACK_ORIGIN))
    for candidate in candidates:
        origin = clean_public_origin(candidate)
        if origin:
            return origin
    return PUBLIC_FALLBACK_ORIGIN


def absolute_short_url(request, alias: str) -> str:
    """Absolute short URL respecting configured SITE_URL behind proxies."""
    return f"{public_origin(request)}/{alias}/"


def format_count(value) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "0"


def humanize_bytes(value: int) -> str:
    units = ["B", "KB", "MB", "GB"]
    size = float(value)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def expiry_state(expires_at) -> str:
    if not expires_at:
        return "never"
    now = timezone.now()
    if expires_at <= now:
        return "expired"
    if (expires_at - now).days < 3:
        return "soon"
    return "later"
