"""Cross-account isolation.

Every resource is addressed by a URL id, so these tests prove that ids belonging
to another account resolve to 404 instead of leaking, editing or deleting data.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.analytics.models import ClickEvent
from apps.biopages.models import BioLink, BioPage
from apps.campaigns.models import Campaign
from apps.developers.authentication import generate_api_key
from apps.developers.models import APIKey, Webhook
from apps.folders.models import Folder
from apps.links.models import ShortLink
from apps.notifications.models import Notification
from apps.qrcodes.models import QRCode

User = get_user_model()
PASSWORD = "Isolation!23"


class CrossAccountIsolationTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="alice", email="alice@example.com", password=PASSWORD
        )
        self.bob = User.objects.create_user(
            username="bob", email="bob@example.com", password=PASSWORD
        )
        self.alice_link = ShortLink.objects.create(
            alias="alice-link",
            owner=self.alice,
            original_url="https://example.com/alice",
            description="Alice secret",
        )
        ClickEvent.objects.create(
            link=self.alice_link,
            referrer="Direct",
            device="desktop",
            os="Windows",
            browser="Chrome",
        )
        self.alice_folder = Folder.objects.create(owner=self.alice, name="Alice folder")
        self.alice_campaign = Campaign.objects.create(owner=self.alice, name="Alice campaign")
        self.alice_qr = QRCode.objects.create(
            owner=self.alice,
            link=self.alice_link,
            name="Alice QR",
            target_url="https://example.com/alice",
        )
        raw, prefix, hashed = generate_api_key()
        self.alice_key = APIKey.objects.create(
            user=self.alice, name="Alice key", prefix=prefix, hashed_key=hashed
        )
        self.alice_hook = Webhook.objects.create(
            user=self.alice,
            name="Alice hook",
            url="https://example.com/hook",
            secret="whsec_isolations",
            events=["link.created"],
        )
        self.alice_notification = Notification.objects.create(
            user=self.alice, title="Alice notification"
        )
        alice_page = BioPage.objects.create(owner=self.alice, title="Alice bio")
        self.alice_bio_link = BioLink.objects.create(
            page=alice_page, label="Alice bio link", url="https://example.com/bio", position=1
        )
        BioPage.objects.create(owner=self.bob, title="Bob bio")
        self.bob_link = ShortLink.objects.create(
            alias="bob-link", owner=self.bob, original_url="https://example.com/bob"
        )
        self.client.force_login(self.bob)

    # -- links -------------------------------------------------------------
    def test_link_pages_and_api_are_scoped(self):
        self.assertEqual(self.client.get("/links/alice-link/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/links/{self.alice_link.pk}/").status_code, 404)
        self.assertEqual(
            self.client.patch(
                f"/api/links/{self.alice_link.pk}/",
                {"description": "hijacked"},
                content_type="application/json",
            ).status_code,
            404,
        )
        self.assertEqual(self.client.delete(f"/api/links/{self.alice_link.pk}/").status_code, 404)
        self.assertEqual(
            self.client.post(f"/api/links/{self.alice_link.pk}/restore/").status_code, 404
        )
        self.assertEqual(
            self.client.post(f"/api/links/{self.alice_link.pk}/duplicate/").status_code, 404
        )
        self.alice_link.refresh_from_db()
        self.assertEqual(self.alice_link.description, "Alice secret")
        self.assertEqual(self.alice_link.status, ShortLink.STATUS_ACTIVE)

    def test_link_list_only_contains_own_links(self):
        payload = self.client.get("/api/links/").json()["data"]
        self.assertEqual(payload["total"], 1)
        self.assertEqual([item["alias"] for item in payload["items"]], ["bob-link"])

    def test_link_cannot_be_moved_into_another_users_folder(self):
        response = self.client.patch(
            f"/api/links/{self.bob_link.pk}/",
            {"folder_id": self.alice_folder.pk},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.bob_link.refresh_from_db()
        self.assertIsNone(self.bob_link.folder_id)

    # -- analytics ---------------------------------------------------------
    def test_analytics_pages_and_export_are_scoped(self):
        self.assertEqual(self.client.get("/analytics/link/alice-link/").status_code, 404)
        self.assertEqual(
            self.client.get("/api/analytics/link/alice-link/").status_code, 404
        )
        self.assertEqual(
            self.client.get("/analytics/export/?link=alice-link").status_code, 404
        )
        overview = self.client.get("/api/analytics/overview/?range=30d").json()["data"]
        self.assertEqual(overview["totals"]["clicks"], 0)
        self.assertNotIn("alice-link", [row["alias"] for row in overview["top_links"]])

    # -- folders and campaigns --------------------------------------------
    def test_folder_detail_is_scoped(self):
        url = f"/api/folders/{self.alice_folder.pk}/"
        self.assertEqual(
            self.client.patch(url, {"name": "Stolen"}, content_type="application/json").status_code,
            404,
        )
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.alice_folder.refresh_from_db()
        self.assertEqual(self.alice_folder.name, "Alice folder")

    def test_campaign_detail_is_scoped(self):
        url = f"/api/campaigns/{self.alice_campaign.pk}/"
        self.assertEqual(
            self.client.patch(url, {"name": "Stolen"}, content_type="application/json").status_code,
            404,
        )
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.alice_campaign.refresh_from_db()
        self.assertEqual(self.alice_campaign.name, "Alice campaign")

    # -- QR codes ----------------------------------------------------------
    def test_qr_codes_are_scoped(self):
        self.assertEqual(self.client.get(f"/qr/{self.alice_qr.pk}/image.png").status_code, 404)
        self.assertEqual(self.client.get(f"/qr/{self.alice_qr.pk}/download/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/qr/{self.alice_qr.pk}/").status_code, 404)
        self.assertEqual(self.client.get("/api/qr/").json()["data"]["items"], [])
        self.assertTrue(QRCode.objects.filter(pk=self.alice_qr.pk).exists())

    def test_qr_cannot_be_created_from_another_users_link(self):
        response = self.client.post(
            "/api/qr/",
            {"link_id": self.alice_link.pk, "name": "Stolen QR"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(QRCode.objects.filter(name="Stolen QR").exists())

    # -- developer resources ----------------------------------------------
    def test_api_keys_are_scoped(self):
        self.assertEqual(
            self.client.delete(f"/api/keys/{self.alice_key.pk}/").status_code, 404
        )
        self.alice_key.refresh_from_db()
        self.assertTrue(self.alice_key.is_active)
        self.assertEqual(self.client.get("/api/keys/").json()["data"]["items"], [])

    def test_webhooks_are_scoped(self):
        url = f"/api/webhooks/{self.alice_hook.pk}/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.patch(url, {"name": "Stolen"}, content_type="application/json").status_code,
            404,
        )
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertTrue(Webhook.objects.filter(pk=self.alice_hook.pk).exists())

    # -- notifications -----------------------------------------------------
    def test_notifications_are_scoped(self):
        self.assertEqual(
            self.client.post(f"/api/notifications/{self.alice_notification.pk}/read/").status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(f"/api/notifications/{self.alice_notification.pk}/").status_code,
            404,
        )
        self.assertEqual(self.client.get("/api/notifications/").json()["data"]["items"], [])
        self.alice_notification.refresh_from_db()
        self.assertFalse(self.alice_notification.is_read)

    # -- bio pages ---------------------------------------------------------
    def test_bio_links_and_public_page_are_scoped(self):
        url = f"/api/bio/links/{self.alice_bio_link.pk}/"
        self.assertEqual(
            self.client.patch(url, {"label": "Stolen"}, content_type="application/json").status_code,
            404,
        )
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.alice_bio_link.refresh_from_db()
        self.assertEqual(self.alice_bio_link.label, "Alice bio link")

        bob_page = self.client.get("/@bob/")
        self.assertEqual(bob_page.status_code, 200)
        self.assertNotContains(bob_page, "Alice bio link")

    # -- dashboard aggregates ---------------------------------------------
    def test_dashboard_counts_only_own_records(self):
        response = self.client.get("/dashboard/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["counts"]["total"], 1)
        self.assertEqual(response.context["counts"]["clicks"], 0)
        self.assertNotContains(response, "alice-link")
