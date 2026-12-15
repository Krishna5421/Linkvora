"""Repair saved QR targets that stored a localhost origin or stale alias."""

import ipaddress
from urllib.parse import urlsplit, urlunsplit

from django.conf import settings
from django.db import migrations


LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "testserver"}


def _is_local_host(host: str) -> bool:
    host = (host or "").strip("[]").lower().rstrip(".")
    if not host or host in LOCAL_HOSTS:
        return True
    if host.endswith((".localhost", ".local", ".internal", ".home", ".lan")):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return not ip.is_global


def repair_targets(apps, schema_editor):
    QRCode = apps.get_model("qrcodes", "QRCode")
    ShortLink = apps.get_model("links", "ShortLink")

    base = (getattr(settings, "SITE_URL", "") or "https://linkvoraurl.vercel.app").rstrip("/")
    base_parts = urlsplit(base)
    if base_parts.scheme not in {"http", "https"} or not base_parts.netloc:
        base = "https://linkvoraurl.vercel.app"
        base_parts = urlsplit(base)
    # Never write a local origin into a public QR code.
    host = (base_parts.hostname or "").lower().rstrip(".")
    if _is_local_host(host):
        base = "https://linkvoraurl.vercel.app"
        base_parts = urlsplit(base)
    origin = f"{base_parts.scheme}://{base_parts.netloc}"

    for qr in QRCode.objects.all().iterator():
        new_target = None
        if qr.link_id:
            alias = (
                ShortLink.objects.filter(pk=qr.link_id)
                .values_list("alias", flat=True)
                .first()
            )
            if alias:
                new_target = f"{origin}/{alias}/"
        if new_target is None:
            raw = (qr.target_url or "").strip()
            try:
                parsed = urlsplit(raw)
                raw_host = (parsed.hostname or "").strip("[]").lower().rstrip(".")
            except ValueError:
                parsed, raw_host = None, ""
            if (
                parsed is not None
                and parsed.scheme.lower() in {"http", "https"}
                and _is_local_host(raw_host)
            ):
                new_target = urlunsplit(
                    (base_parts.scheme or "https", base_parts.netloc, parsed.path or "/", parsed.query, parsed.fragment)
                )
        if new_target and new_target != qr.target_url:
            QRCode.objects.filter(pk=qr.pk).update(target_url=new_target)


class Migration(migrations.Migration):

    dependencies = [
        ("links", "0001_initial"),
        ("qrcodes", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(repair_targets, migrations.RunPython.noop),
    ]
