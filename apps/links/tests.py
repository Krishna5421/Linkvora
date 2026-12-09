"""Link creation, redirect engine, ownership, API and analytics tests."""

import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from apps.analytics.models import ClickEvent
from apps.developers.authentication import generate_api_key
from apps.developers.models import APIKey
from apps.links.models import ShortLink

User = get_user_model()
PASSWORD = "Sup3rSecret!23"
CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


class LinkAPITests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="owner", email="owner@example.com", password=PASSWORD
        )

    def create_link(self, **overrides):
        payload = {"url": "https://example.com/destination"}
        payload.update(overrides)
        return self.client.post("/api/links/", payload, content_type="application/json")

    def test_guest_can_shorten_without_account(self):
        response = self.create_link()
        self.assertEqual(response.status_code, 201)
        data = response.json()["data"]
        self.assertTrue(data["short_url"].endswith(f"/{data['alias']}/"))
        link = ShortLink.objects.get(alias=data["alias"])
        self.assertIsNone(link.owner)
        self.assertIsNotNone(link.guest_session)

    def test_invalid_and_unsafe_urls_are_rejected(self):
        for bad in ["javascript:alert(1)", "file:///etc/passwd", "not-a-url", "http://127.0.0.1/"]:
            response = self.create_link(url=bad)
            self.assertEqual(response.status_code, 400, bad)
            self.assertFalse(response.json()["success"])

    def test_duplicate_alias_is_rejected_with_structured_error(self):
        ShortLink.objects.create(alias="spring", original_url="https://example.com/a")
        response = self.create_link(alias="spring")
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertIn("alias", body["errors"])
        self.assertIn("already taken", body["message"].lower())

    def test_authenticated_creation_and_listing(self):
        self.client.force_login(self.user)
        response = self.create_link(alias="mine", description="Mine")
        self.assertEqual(response.status_code, 201)

        listing = self.client.get("/api/links/?q=mine")
        self.assertEqual(listing.status_code, 200)
        data = listing.json()["data"]
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["items"][0]["alias"], "mine")
        self.assertEqual(data["items"][0]["description"], "Mine")

    def test_owner_cannot_edit_another_users_link(self):
        other = User.objects.create_user(
            username="other", email="other@example.com", password=PASSWORD
        )
        link = ShortLink.objects.create(alias="secret", owner=other, original_url="https://example.com/x")
        self.client.force_login(self.user)
        response = self.client.patch(
            f"/api/links/{link.pk}/",
            {"description": "hijacked"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)
        link.refresh_from_db()
        self.assertEqual(link.description, "")

    def test_api_key_authentication(self):
        raw, prefix, hashed = generate_api_key()
        APIKey.objects.create(user=self.user, name="test", prefix=prefix, hashed_key=hashed)
        response = self.client.post(
            "/api/links/",
            {"url": "https://example.com/api", "alias": "viaapi"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {raw}",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(ShortLink.objects.get(alias="viaapi").owner, self.user)

    def test_api_key_cannot_list_links(self):
        raw, prefix, hashed = generate_api_key()
        APIKey.objects.create(user=self.user, name="test", prefix=prefix, hashed_key=hashed)
        response = self.client.get("/api/links/", HTTP_AUTHORIZATION=f"Bearer {raw}")
        self.assertEqual(response.status_code, 403)

    def test_archive_and_restore(self):
        self.client.force_login(self.user)
        link = ShortLink.objects.create(alias="archive-me", owner=self.user, original_url="https://example.com/a")
        response = self.client.delete(f"/api/links/{link.pk}/")
        self.assertEqual(response.status_code, 200)
        link.refresh_from_db()
        self.assertEqual(link.status, "archived")

        restore = self.client.post(f"/api/links/{link.pk}/restore/")
        self.assertEqual(restore.status_code, 200)
        link.refresh_from_db()
        self.assertEqual(link.status, "active")

    def test_duplicate_creates_new_alias(self):
        self.client.force_login(self.user)
        link = ShortLink.objects.create(alias="original", owner=self.user, original_url="https://example.com/a")
        response = self.client.post(f"/api/links/{link.pk}/duplicate/")
        self.assertEqual(response.status_code, 201)
        clone = ShortLink.objects.get(alias=response.json()["data"]["alias"])
        self.assertNotEqual(clone.alias, link.alias)
        self.assertEqual(clone.original_url, link.original_url)


class RedirectTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="clicker", email="clicker@example.com", password=PASSWORD
        )

    def test_active_link_redirects_and_records_click(self):
        link = ShortLink.objects.create(
            alias="go", owner=self.user, original_url="https://example.com/target?x=1"
        )
        response = self.client.get("/go/", HTTP_USER_AGENT=CHROME)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "https://example.com/target?x=1")
        link.refresh_from_db()
        self.assertEqual(link.clicks_count, 1)
        event = ClickEvent.objects.get(link=link)
        self.assertEqual(event.device, "desktop")
        self.assertEqual(event.browser, "Chrome")
        self.assertFalse(event.is_bot)
        self.assertTrue(event.visitor_hash)

    def test_bot_clicks_are_recorded_but_not_counted(self):
        link = ShortLink.objects.create(alias="bot", owner=self.user, original_url="https://example.com/b")
        response = self.client.get("/bot/", HTTP_USER_AGENT="Googlebot/2.1 (+http://www.google.com/bot.html)")
        self.assertEqual(response.status_code, 302)
        link.refresh_from_db()
        self.assertEqual(link.clicks_count, 0)
        self.assertTrue(ClickEvent.objects.get(link=link).is_bot)

    def test_missing_link_returns_404(self):
        response = self.client.get("/does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "find this link", status_code=404)

    def test_expired_link_returns_410(self):
        ShortLink.objects.create(
            alias="old",
            owner=self.user,
            original_url="https://example.com/old",
            expires_at=timezone.now() - timedelta(hours=1),
        )
        response = self.client.get("/old/")
        self.assertEqual(response.status_code, 410)
        self.assertContains(response, "expired", status_code=410)

    def test_disabled_link_returns_403(self):
        ShortLink.objects.create(
            alias="off", owner=self.user, original_url="https://example.com/off", status="disabled"
        )
        self.assertEqual(self.client.get("/off/").status_code, 403)

    def test_archived_link_returns_410(self):
        ShortLink.objects.create(
            alias="gone", owner=self.user, original_url="https://example.com/gone", status="archived"
        )
        self.assertEqual(self.client.get("/gone/").status_code, 410)

    def test_password_protected_link(self):
        link = ShortLink.objects.create(alias="locked", owner=self.user, original_url="https://example.com/locked")
        link.set_password("open-sesame")
        link.save()

        page = self.client.get("/locked/")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Protected", status_code=200)

        wrong = self.client.post("/locked/unlock/", {"password": "nope"})
        self.assertEqual(wrong.status_code, 401)

        correct = self.client.post("/locked/unlock/", {"password": "open-sesame"})
        self.assertEqual(correct.status_code, 302)
        self.assertEqual(self.client.get("/locked/").status_code, 302)


class AnalyticsAPITests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="stats", email="stats@example.com", password=PASSWORD
        )
        self.client.force_login(self.user)
        self.link = ShortLink.objects.create(
            alias="tracked", owner=self.user, original_url="https://example.com/tracked"
        )

    def test_overview_returns_real_aggregates(self):
        for _ in range(3):
            self.client.get("/tracked/", HTTP_USER_AGENT=CHROME)

        response = self.client.get("/api/analytics/overview/?range=30d")
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(data["totals"]["clicks"], 3)
        self.assertGreaterEqual(data["totals"]["unique_visitors"], 1)
        self.assertGreaterEqual(len(data["series"]), 30)
        self.assertEqual(data["devices"][0]["label"], "desktop")
        self.assertEqual(data["top_links"][0]["alias"], "tracked")

    def test_link_analytics_scoped_to_owner(self):
        other = User.objects.create_user(
            username="nosy", email="nosy@example.com", password=PASSWORD
        )
        ShortLink.objects.create(alias="private", owner=other, original_url="https://example.com/private")
        response = self.client.get("/api/analytics/link/private/")
        self.assertEqual(response.status_code, 404)

    def test_csv_export_is_scoped_and_streams(self):
        self.client.get("/tracked/", HTTP_USER_AGENT=CHROME)
        response = self.client.get("/analytics/export/?range=30d")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        body = response.content.decode()
        self.assertIn("short_url,destination,clicked_at", body)
        self.assertIn("tracked", body)
