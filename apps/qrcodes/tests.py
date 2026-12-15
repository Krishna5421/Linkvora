"""QR generation, preview and access-control tests."""

from datetime import timedelta
from unittest.mock import patch
from urllib.parse import urlsplit

import segno
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.core.utils import UrlError, absolute_short_url, normalize_url
from apps.links.models import ShortLink

from .models import QRCode
from .services import QRError, normalize_qr_target, qr_png_bytes

User = get_user_model()
PASSWORD = "Sup3rSecret!23"


class QRTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="qruser", email="qr@example.com", password=PASSWORD, email_verified=True
        )

    def test_guest_can_generate_and_download_qr(self):
        response = self.client.post(
            "/api/qr/",
            {"url": "https://example.com/qr", "size": 320},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()["data"]
        self.assertTrue(data["png_url"].startswith("/qr/"))

        png = self.client.get(data["png_url"])
        self.assertEqual(png.status_code, 200)
        self.assertEqual(png["Content-Type"], "image/png")
        self.assertGreater(len(png.content), 200)

        svg = self.client.get(data["svg_url"])
        self.assertEqual(svg.status_code, 200)
        self.assertIn(b"<svg", svg.content[:200])

    def test_preview_is_stateless_and_validates_url(self):
        ok = self.client.post(
            "/api/qr/preview/",
            {"url": "https://example.com", "fg_color": "#8067FF", "bg_color": "#FFFFFF"},
            content_type="application/json",
        )
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.json()["data"]["data_uri"].startswith("data:image/png;base64,"))

        bad = self.client.post(
            "/api/qr/preview/", {"url": "javascript:alert(1)"}, content_type="application/json"
        )
        self.assertEqual(bad.status_code, 400)

    def test_qr_from_owned_link_encodes_short_url(self):
        self.client.force_login(self.user)
        link = ShortLink.objects.create(alias="qlink", owner=self.user, original_url="https://example.com/l")
        response = self.client.post(
            "/api/qr/", {"link_id": link.pk, "name": "Owned"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 201)
        qr = QRCode.objects.get(pk=response.json()["data"]["id"])
        self.assertTrue(qr.target_url.endswith("/qlink/"))

    def test_other_user_cannot_read_saved_qr(self):
        qr = QRCode.objects.create(
            owner=self.user, name="Private", target_url="https://example.com/private"
        )
        stranger = User.objects.create_user(
            username="stranger", email="stranger@example.com", password=PASSWORD, email_verified=True
        )
        self.client.force_login(stranger)
        self.assertEqual(self.client.get(f"/qr/{qr.pk}/image.png").status_code, 404)

    def test_rename_and_delete(self):
        self.client.force_login(self.user)
        qr = QRCode.objects.create(
            owner=self.user, name="Old", target_url="https://example.com/old"
        )
        renamed = self.client.patch(
            f"/api/qr/{qr.pk}/", {"name": "New name"}, content_type="application/json"
        )
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(QRCode.objects.get(pk=qr.pk).name, "New name")

        deleted = self.client.delete(f"/api/qr/{qr.pk}/")
        self.assertEqual(deleted.status_code, 200)
        self.assertFalse(QRCode.objects.filter(pk=qr.pk).exists())


class QRProductionURLTests(TestCase):
    """Regression tests: scanned QR codes must point at the HTTPS production URL."""

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="qrprod", email="qrprod@example.com", password=PASSWORD, email_verified=True
        )

    def test_loopback_site_url_is_never_encoded_in_qr_codes(self):
        self.client.force_login(self.user)
        link = ShortLink.objects.create(
            alias="qrprod", owner=self.user, original_url="https://example.com/dest"
        )
        with override_settings(
            SITE_URL="http://127.0.0.1:8000", CANONICAL_URL="http://127.0.0.1:8000"
        ):
            self.assertEqual(link.public_url, "https://linkvoraurl.vercel.app/qrprod/")
            self.assertEqual(
                absolute_short_url(None, link.alias), "https://linkvoraurl.vercel.app/qrprod/"
            )
            response = self.client.post(
                "/api/qr/",
                {"link_id": link.pk, "name": "Prod QR"},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 201)
        data = response.json()["data"]
        self.assertEqual(data["target_url"], "https://linkvoraurl.vercel.app/qrprod/")
        qr = QRCode.objects.get(pk=data["id"])
        self.assertEqual(qr.target_url, "https://linkvoraurl.vercel.app/qrprod/")
        self.assertNotIn("127.0.0.1", qr.target_url)
        self.assertTrue(qr.target_url.startswith("https://"))

    @override_settings(SITE_URL="https://linkvora.test", CANONICAL_URL="https://linkvora.test")
    def test_png_and_svg_encode_the_exact_short_url(self):
        self.client.force_login(self.user)
        link = ShortLink.objects.create(
            alias="scanme", owner=self.user, original_url="https://example.com/scan"
        )
        created = self.client.post(
            "/api/qr/",
            {"link_id": link.pk, "name": "Scan me", "size": 420},
            content_type="application/json",
        )
        self.assertEqual(created.status_code, 201)
        data = created.json()["data"]
        self.assertEqual(data["target_url"], "https://linkvora.test/scanme/")

        real_make = segno.make
        with patch("apps.qrcodes.services.segno.make", side_effect=real_make) as mocked:
            png = self.client.get(data["png_url"])
            svg = self.client.get(data["svg_url"])
        self.assertEqual(png.status_code, 200)
        self.assertEqual(png["Content-Type"], "image/png")
        self.assertTrue(png.content.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertIn("attachment;", png["Content-Disposition"])
        self.assertEqual(svg.status_code, 200)
        self.assertEqual(svg["Content-Type"], "image/svg+xml")
        self.assertIn(b"<svg", svg.content)
        self.assertIn(b"</svg>", svg.content)
        encoded = [call.args[0] for call in mocked.call_args_list]
        self.assertEqual(encoded, ["https://linkvora.test/scanme/", "https://linkvora.test/scanme/"])

    @override_settings(SITE_URL="http://127.0.0.1:8000", CANONICAL_URL="http://127.0.0.1:8000")
    def test_public_tools_short_url_and_qr_use_production_https(self):
        shortened = self.client.post(
            "/api/links/",
            {"url": "https://example.com/tool", "alias": "toolqr"},
            content_type="application/json",
        )
        self.assertEqual(shortened.status_code, 201)
        short_url = shortened.json()["data"]["short_url"]
        self.assertEqual(short_url, "https://linkvoraurl.vercel.app/toolqr/")

        qr = self.client.post(
            "/api/qr/",
            {"url": short_url, "name": "Tools QR"},
            content_type="application/json",
        )
        self.assertEqual(qr.status_code, 201)
        self.assertEqual(qr.json()["data"]["target_url"], short_url)

    @override_settings(SITE_URL="http://127.0.0.1:8000", CANONICAL_URL="http://127.0.0.1:8000")
    def test_saved_legacy_local_qr_target_is_repaired_when_served(self):
        self.client.force_login(self.user)
        link = ShortLink.objects.create(
            alias="legacy", owner=self.user, original_url="https://example.com/legacy"
        )
        qr = QRCode.objects.create(
            owner=self.user,
            link=link,
            name="Legacy",
            target_url="http://127.0.0.1:8011/legacy/",
        )
        listing = self.client.get("/api/qr/").json()["data"]["items"]
        self.assertEqual(listing[0]["target_url"], "https://linkvoraurl.vercel.app/legacy/")

        real_make = segno.make
        with patch("apps.qrcodes.services.segno.make", side_effect=real_make) as mocked:
            image = self.client.get(f"/qr/{qr.pk}/image.png")
            download = self.client.get(f"/qr/{qr.pk}/download/?format=svg")
        self.assertEqual(image.status_code, 200)
        self.assertEqual(download.status_code, 200)
        encoded = [call.args[0] for call in mocked.call_args_list]
        self.assertEqual(
            encoded,
            ["https://linkvoraurl.vercel.app/legacy/", "https://linkvoraurl.vercel.app/legacy/"],
        )

    @override_settings(SITE_URL="https://linkvora.test", CANONICAL_URL="https://linkvora.test")
    def test_dashboard_qr_page_uses_configured_public_link_url(self):
        self.client.force_login(self.user)
        ShortLink.objects.create(
            alias="dashqr", owner=self.user, original_url="https://example.com/dash"
        )
        page = self.client.get("/qr/")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'data-url="https://linkvora.test/dashqr/"')
        self.assertNotContains(page, 'data-url="http://testserver')

    @override_settings(SITE_URL="http://127.0.0.1:8000", CANONICAL_URL="http://127.0.0.1:8000")
    def test_landing_hero_qr_uses_production_https_url(self):
        cache.clear()
        self.addCleanup(cache.clear)
        with patch(
            "apps.qrcodes.services.qr_data_uri", return_value="data:image/png;base64,AA=="
        ) as mocked:
            response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mocked.call_args.args[0], "https://linkvoraurl.vercel.app")

    @override_settings(SITE_URL="https://linkvora.test", CANONICAL_URL="https://linkvora.test")
    def test_changing_link_alias_updates_linked_qr_target(self):
        self.client.force_login(self.user)
        link = ShortLink.objects.create(
            alias="before", owner=self.user, original_url="https://example.com/move"
        )
        qr = QRCode.objects.create(
            owner=self.user, link=link, name="Mine", target_url=link.public_url
        )
        response = self.client.patch(
            f"/api/links/{link.pk}/", {"alias": "after"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200, response.content)
        qr.refresh_from_db()
        self.assertEqual(qr.target_url, "https://linkvora.test/after/")
        redirect = self.client.get("/after/")
        self.assertEqual(redirect.status_code, 302)
        self.assertEqual(redirect["Location"], "https://example.com/move")

    @override_settings(SITE_URL="https://linkvora.test", CANONICAL_URL="https://linkvora.test")
    def test_scanned_qr_target_follows_redirect_states(self):
        self.client.force_login(self.user)
        active = ShortLink.objects.create(
            alias="qrflow", owner=self.user, original_url="https://example.com/flow"
        )
        created = self.client.post(
            "/api/qr/",
            {"link_id": active.pk, "name": "Flow QR"},
            content_type="application/json",
        )
        target = created.json()["data"]["target_url"]
        self.assertEqual(urlsplit(target).netloc, "linkvora.test")
        path = urlsplit(target).path
        self.assertEqual(path, "/qrflow/")
        redirect = self.client.get(path)
        self.assertEqual(redirect.status_code, 302)
        self.assertEqual(redirect["Location"], "https://example.com/flow")

        locked = ShortLink.objects.create(
            alias="qrlock", owner=self.user, original_url="https://example.com/locked"
        )
        locked.set_password("open-sesame")
        locked.save()
        self.assertEqual(self.client.get("/qrlock/").status_code, 200)
        unlock = self.client.post("/qrlock/unlock/", {"password": "open-sesame"})
        self.assertEqual(unlock.status_code, 302)
        self.assertEqual(self.client.get("/qrlock/").status_code, 302)

        disabled = ShortLink.objects.create(
            alias="qroff", owner=self.user, original_url="https://example.com/off", status="disabled"
        )
        self.assertEqual(self.client.get(f"/{disabled.alias}/").status_code, 403)

        expired = ShortLink.objects.create(
            alias="qrold",
            owner=self.user,
            original_url="https://example.com/old",
            expires_at=timezone.now() - timedelta(hours=1),
        )
        self.assertEqual(self.client.get(f"/{expired.alias}/").status_code, 410)

    @override_settings(SITE_URL="http://127.0.0.1:8000", CANONICAL_URL="http://127.0.0.1:8000")
    def test_qr_service_rejects_localhost_and_normalizes_old_targets(self):
        self.assertEqual(
            normalize_qr_target("http://localhost:8000/abc/?x=1#top"),
            "https://linkvoraurl.vercel.app/abc/?x=1#top",
        )
        self.assertEqual(
            normalize_qr_target("https://linkvora.test/abc/"), "https://linkvora.test/abc/"
        )
        with self.assertRaises(QRError):
            qr_png_bytes("http://127.0.0.1:8000/abc/")
        with self.assertRaises(QRError):
            qr_png_bytes("http://localhost:8000/abc/")
        with self.assertRaises(UrlError):
            normalize_url("http://127.0.0.1:8000/abc/")

    @override_settings(SITE_URL="https://linkvoraurl.vercel.app", CANONICAL_URL="https://linkvoraurl.vercel.app")
    def test_legacy_local_qr_rows_are_repaired_by_data_migration(self):
        import importlib

        migration = importlib.import_module(
            "apps.qrcodes.migrations.0002_repair_local_qr_targets"
        )
        from django.apps import apps as django_apps

        link = ShortLink.objects.create(
            alias="migrated", owner=self.user, original_url="https://example.com/mig"
        )
        legacy = QRCode.objects.create(
            owner=self.user,
            link=link,
            name="Legacy local",
            target_url="http://127.0.0.1:8011/old-alias/",
        )
        raw = QRCode.objects.create(
            owner=self.user,
            name="Legacy raw",
            target_url="http://localhost:3000/landing",
        )

        class HistoricalApps:
            @staticmethod
            def get_model(app_label, model_name):
                return django_apps.get_model(app_label, model_name)

        migration.repair_targets(HistoricalApps, None)
        legacy.refresh_from_db()
        raw.refresh_from_db()
        self.assertEqual(legacy.target_url, "https://linkvoraurl.vercel.app/migrated/")
        self.assertEqual(raw.target_url, "https://linkvoraurl.vercel.app/landing")
