"""Guest session helpers — create, read and migrate anonymous link ownership."""

import logging
import secrets

from django.db import transaction

from .models import GuestSession

logger = logging.getLogger("linkvora")

SESSION_ID_KEY = "lv_guest_id"
SESSION_TOKEN_KEY = "lv_guest_token"


def get_guest_session(request, create: bool = False) -> GuestSession | None:
    """Return the guest session bound to this browser session.

    A database row is only created when ``create`` is true, so ordinary page
    views never write to the guest table.
    """
    cached = getattr(request, "guest_session", None)
    if cached is not None:
        return cached

    session = getattr(request, "session", None)
    if session is None:
        return None

    guest_id = session.get(SESSION_ID_KEY)
    if guest_id:
        guest = GuestSession.objects.filter(pk=guest_id).first()
        if guest:
            request.guest_session = guest
            return guest

    if not create:
        return None

    if session.session_key is None:
        session.create()

    guest = GuestSession.objects.create(
        key=session.session_key or secrets.token_hex(16),
        token=secrets.token_urlsafe(24),
    )
    session[SESSION_ID_KEY] = guest.pk
    session[SESSION_TOKEN_KEY] = guest.token
    request.guest_session = guest
    return guest


def migrate_guest_links(request, user) -> int:
    """Attach links created by this browser's guest session to a new account.

    Ownership is proven by the server-side session record (session key + token),
    never by ids supplied by the client.
    """
    from apps.links.models import ShortLink

    guest = get_guest_session(request, create=False)
    if not guest:
        return 0

    if not guest.converted_to_id:
        guest.converted_to = user
    guest.save(update_fields=["converted_to", "last_seen_at"])

    with transaction.atomic():
        migrated = ShortLink.objects.filter(guest_session=guest, owner__isnull=True).update(
            owner=user, guest_session=None
        )

    request.session.pop(SESSION_ID_KEY, None)
    request.session.pop(SESSION_TOKEN_KEY, None)
    request.guest_session = None

    if migrated:
        logger.info("Migrated %s guest links to user %s", migrated, user.pk)
    return migrated
