"""Link module constants and alias validation."""

from django.conf import settings

from apps.accounts.constants import RESERVED_ALIASES

ALIAS_MIN_LENGTH = 3
ALIAS_MAX_LENGTH = 40
ALIAS_RE = r"^[A-Za-z0-9](?:[A-Za-z0-9_-]{1,38}[A-Za-z0-9])?$"

GENERATED_ALIAS_LENGTH = getattr(settings, "LINK_ALIAS_LENGTH", 7)


def validate_alias(alias: str, *, allow_reserved: bool = False) -> str | None:
    """Return an error message when the alias is not acceptable."""
    import re

    value = (alias or "").strip()
    if len(value) < ALIAS_MIN_LENGTH:
        return f"Custom aliases need at least {ALIAS_MIN_LENGTH} characters."
    if len(value) > ALIAS_MAX_LENGTH:
        return f"Custom aliases can be at most {ALIAS_MAX_LENGTH} characters."
    if not re.match(ALIAS_RE, value):
        return "Use letters, numbers, hyphens and underscores. Start and end with a letter or number."
    if value.lower() in RESERVED_ALIASES and not allow_reserved:
        return "That alias is reserved. Please choose another one."
    return None
