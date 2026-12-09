"""QR generation, preview and access-control tests."""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from apps.links.models import ShortLink

from .models import QRCode

User = get_user_model()
PASSWORD = "Sup3rSecret!23"


class QRTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="qruser", email="qr@example.com", password=PASSWORD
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
            username="stranger", email="stranger@example.com", password=PASSWORD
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
