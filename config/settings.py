"""
Linkvora — Django settings.

Configuration is environment driven. Local development defaults to SQLite so the
project starts with zero setup; production reads a PostgreSQL (Supabase) URL from
``DATABASE_URL`` and refuses to boot without a real ``SECRET_KEY``.
"""

import ipaddress
import mimetypes
import os
from pathlib import Path
from urllib.parse import urlsplit

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# WhiteNoise derives content types from this table; Python does not know the
# web app manifest extension on every platform.
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("image/webp", ".webp")


def env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def env_bool(key: str, default: bool = False) -> bool:
    raw = os.environ.get(key)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_list(key: str, default: str = "") -> list[str]:
    raw = os.environ.get(key, default)
    return [part.strip() for part in str(raw).split(",") if part.strip()]


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------
DEBUG = env_bool("DEBUG", True)
SECRET_KEY = env("SECRET_KEY")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "django-insecure-linkvora-local-development-key-change-me"
    else:
        raise RuntimeError("SECRET_KEY must be configured when DEBUG=False.")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver,.vercel.app")

SITE_NAME = "Linkvora"
SITE_TAGLINE = "Long Links. Short Stories."

# Public origin used in short links, QR codes, emails and canonical tags. A
# loopback/local value in the environment must never leak into a public URL.
DEFAULT_PUBLIC_URL = "https://linkvoraurl.vercel.app"


def _public_origin(value: str, fallback: str) -> str:
    raw = (value or "").strip().rstrip("/")
    if not raw:
        return fallback
    try:
        parsed = urlsplit(raw)
        host = (parsed.hostname or "").strip("[]").lower().rstrip(".")
        port = parsed.port
    except ValueError:
        return fallback
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or not host or parsed.username or parsed.password:
        return fallback
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1", "testserver"} or host.endswith(
        (".localhost", ".local", ".internal", ".home", ".lan")
    ):
        return fallback
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and not ip.is_global:
        return fallback
    netloc = f"[{host}]" if ":" in host else host
    if port and not (
        (scheme == "https" and port == 443) or (scheme == "http" and port == 80)
    ):
        netloc = f"{netloc}:{port}"
    # Public origins always use HTTPS so scanned QR codes open a secure URL.
    return f"https://{netloc}"


SITE_URL = _public_origin(env("SITE_URL", ""), DEFAULT_PUBLIC_URL)

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "rest_framework",
    "apps.core",
    "apps.accounts",
    "apps.links",
    "apps.analytics",
    "apps.qrcodes",
    "apps.folders",
    "apps.campaigns",
    "apps.utm",
    "apps.biopages",
    "apps.notifications",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.GuestSessionMiddleware",
    "apps.core.middleware.RequireVerifiedEmailMiddleware",
]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.site",
            ],
        },
    },
]

# ---------------------------------------------------------------------------
# Database — Supabase PostgreSQL in production, SQLite for local development
# ---------------------------------------------------------------------------
# Vercel sets VERCEL=1 inside its build and function runtimes.
ON_VERCEL = bool(os.environ.get("VERCEL"))

# Serverless functions are frozen between requests, so a persistent Django
# connection cannot be reused — Supabase's pooler holds the real connections.
DB_CONN_MAX_AGE = int(env("DB_CONN_MAX_AGE", "0" if ON_VERCEL else "60"))

DATABASE_URL = env("DATABASE_URL")
# A local run must not pay a ~130 ms pooler round-trip per query. Setting
# USE_LOCAL_DB=True in .env keeps local development on SQLite while Vercel (and
# any deployment without the flag) keeps using Supabase through DATABASE_URL.
USE_LOCAL_DB = env_bool("USE_LOCAL_DB", False)

# A serverless deployment must never fall back to SQLite: the function disk is
# read-only apart from /tmp, so data would silently disappear. Fail the build
# instead of starting in a broken state.
if ON_VERCEL and (USE_LOCAL_DB or not DATABASE_URL):
    raise RuntimeError(
        "Vercel requires DATABASE_URL set to the Supabase pooler URI and "
        "USE_LOCAL_DB unset or False. Refusing to start on an ephemeral "
        "SQLite database."
    )

if DATABASE_URL and not USE_LOCAL_DB:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=DB_CONN_MAX_AGE,
            conn_health_checks=DB_CONN_MAX_AGE > 0,
            ssl_require=env_bool("DB_SSL_REQUIRE", not DEBUG),
        )
    }
    # Supabase's connection pooler runs in transaction mode, where PostgreSQL
    # server-side cursors are not available. The ORM does not need them.
    DISABLE_SERVER_SIDE_CURSORS = True
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

CONN_MAX_AGE = DB_CONN_MAX_AGE

# ---------------------------------------------------------------------------
# Cache / rate limiting
# ---------------------------------------------------------------------------
REDIS_URL = env("REDIS_URL")
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "linkvora-local",
        }
    }

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/dashboard/"
LOGOUT_REDIRECT_URL = "/"

SESSION_COOKIE_NAME = "linkvora_session"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False  # read by the fetch helper
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_TRUSTED_ORIGINS = env_list(
    "CSRF_TRUSTED_ORIGINS", "https://*.vercel.app" if not DEBUG else ""
)

# ---------------------------------------------------------------------------
# Static files
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
# Overridable so a serverless runtime can collect into a writable directory.
STATIC_ROOT = Path(env("STATIC_ROOT") or (BASE_DIR / "staticfiles"))
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "whitenoise.storage.CompressedStaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}
WHITENOISE_MAX_AGE = 60 * 60 * 24 * 30
# WhiteNoise ships a fixed media-type table; teach it the PWA manifest.
WHITENOISE_MIMETYPES = {".webmanifest": "application/manifest+json"}

# No user uploads are accepted anywhere in Linkvora (profile pictures are
# intentionally not part of v1), so MEDIA is intentionally not configured.

# ---------------------------------------------------------------------------
# Email — Brevo Transactional API in production, console in development
#
# There is exactly one production transport: the Brevo transactional API with
# BREVO_API_KEY. Without a key (local development) messages are rendered and
# printed by Django's console backend instead of leaving the machine.
# ---------------------------------------------------------------------------
SUPPORT_EMAIL = env("SUPPORT_EMAIL", "hello@linkvora.app").strip()
# Brevo's own variable names are preferred. The EMAIL_SENDER_* names stay
# supported so an existing deployment keeps working after the upgrade.
EMAIL_SENDER_NAME = (
    env("BREVO_SENDER_NAME") or env("EMAIL_SENDER_NAME", SITE_NAME)
).strip()
EMAIL_SENDER_ADDRESS = (
    env("BREVO_SENDER_EMAIL") or env("EMAIL_SENDER_ADDRESS") or SUPPORT_EMAIL
).strip()
EMAIL_REPLY_TO = env("EMAIL_REPLY_TO", SUPPORT_EMAIL).strip()
DEFAULT_FROM_EMAIL = f"{EMAIL_SENDER_NAME} <{EMAIL_SENDER_ADDRESS}>"
REPORT_NOTIFICATION_EMAIL = SUPPORT_EMAIL

BREVO_API_KEY = env("BREVO_API_KEY").strip()
EMAIL_DELIVERY = env("EMAIL_DELIVERY") or ("brevo" if BREVO_API_KEY else "console")
# Django's backend is only used when Brevo is not configured (console) and by
# tests that swap in the in-memory backend; Brevo traffic never passes through it.
EMAIL_BACKEND = env("EMAIL_BACKEND") or "django.core.mail.backends.console.EmailBackend"
EMAIL_CONFIGURED = bool(BREVO_API_KEY)
PASSWORD_RESET_TIMEOUT = 60 * 60 * 3

# ---------------------------------------------------------------------------
# Canonical origin (absolute URLs, emails, short links)
# ---------------------------------------------------------------------------
CANONICAL_URL = _public_origin(env("CANONICAL_URL", ""), SITE_URL)

# ---------------------------------------------------------------------------
# Uptime / health checks
# ---------------------------------------------------------------------------
HEALTH_CHECK_TOKEN = env("HEALTH_CHECK_TOKEN")

# ---------------------------------------------------------------------------
# REST framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]
    + (["rest_framework.renderers.BrowsableAPIRenderer"] if DEBUG else []),
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "EXCEPTION_HANDLER": "apps.core.errors.api_exception_handler",
}
APPEND_SLASH = True

# ---------------------------------------------------------------------------
# Product configuration
# ---------------------------------------------------------------------------
LINK_ALIAS_LENGTH = 7
QR_DEFAULT_SIZE = 360
MAX_LINK_DESTINATIONS = 2000
ANALYTICS_RETENTION_DAYS = int(env("ANALYTICS_RETENTION_DAYS", "365"))

RATE_LIMITS = {
    "shorten_guest": int(env("RATE_LIMIT_GUEST_SHORTEN", "20")),
    "shorten_user": int(env("RATE_LIMIT_USER_SHORTEN", "120")),
    "login": int(env("RATE_LIMIT_LOGIN", "10")),
    "report": int(env("RATE_LIMIT_REPORT", "5")),
    "password_gate": int(env("RATE_LIMIT_PASSWORD_GATE", "12")),
}
RATE_WINDOW_SECONDS = int(env("RATE_WINDOW_SECONDS", "3600"))

# ---------------------------------------------------------------------------
# Security hardening
#
# Everything here is resolved from the environment so one codebase serves both
# a local HTTP run and Vercel's HTTPS deployment. python-dotenv keeps the last
# definition of a duplicated key, so each name must appear once in .env.
# ---------------------------------------------------------------------------
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024 * 2
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024 * 2

# Secure defaults for a real deployment; a local run opts out via .env.
# Vercel always terminates TLS, so the redirect cannot be switched off there
# even when a copied .env still holds the local value.
SECURE_SSL_REDIRECT = (
    True if ON_VERCEL else env_bool("SECURE_SSL_REDIRECT", not DEBUG)
)
SECURE_HSTS_SECONDS = max(0, int(env("SECURE_HSTS_SECONDS", "0" if DEBUG else "3600")))

# True only where TLS is actually served: Vercel always is, and a self-hosted
# deployment is when it redirects to HTTPS or sends HSTS.
HTTPS_ENABLED = ON_VERCEL or (
    not DEBUG and (SECURE_SSL_REDIRECT or SECURE_HSTS_SECONDS > 0)
)

# Vercel terminates TLS at its edge and forwards the original scheme in
# X-Forwarded-Proto, so the header is trusted there. Plain local HTTP does not
# set it, and trusting it locally would let a request masquerade as secure.
SECURE_PROXY_SSL_HEADER = (
    ("HTTP_X_FORWARDED_PROTO", "https") if HTTPS_ENABLED else None
)

# Mark cookies Secure only when the request really is HTTPS, otherwise a local
# HTTP run would set cookies the browser never sends back (broken login/CSRF).
SESSION_COOKIE_SECURE = HTTPS_ENABLED
CSRF_COOKIE_SECURE = HTTPS_ENABLED
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
SECURE_HSTS_PRELOAD = False

# ---------------------------------------------------------------------------
# Release identifier (health check + deploy traceability)
# ---------------------------------------------------------------------------
RELEASE = env("RELEASE", env("VERCEL_GIT_COMMIT_SHA", "")) or "dev"

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "[{levelname}] {asctime} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        "linkvora": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO"), "propagate": False},
    },
}
