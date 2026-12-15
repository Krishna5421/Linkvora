"""Link creation, redirect engine, ownership, API and analytics tests."""

import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from apps.analytics.models import ClickEvent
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
            username="owner", email="owner@example.com", password=PASSWORD, email_verified=True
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
            username="other", email="other@example.com", password=PASSWORD, email_verified=True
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

    def test_archive_removes_link_from_all_links(self):
        self.client.force_login(self.user)
        ShortLink.objects.create(alias="keep", owner=self.user, original_url="https://example.com/keep")
        archived = ShortLink.objects.create(
            alias="gone", owner=self.user, original_url="https://example.com/gone"
        )

        response = self.client.delete(f"/api/links/{archived.pk}/")
        self.assertEqual(response.status_code, 200)
        archived.refresh_from_db()
        self.assertEqual(archived.status, "archived")
        self.assertIsNotNone(archived.archived_at)

        listing = self.client.get("/api/links/").json()["data"]
        self.assertEqual([item["alias"] for item in listing["items"]], ["keep"])
        self.assertEqual(listing["total"], 1)
        self.assertEqual(listing["counts"]["all"], 1)
        self.assertEqual(listing["counts"]["archived"], 1)

        archived_list = self.client.get("/api/links/?status=archived").json()["data"]
        self.assertEqual([item["alias"] for item in archived_list["items"]], ["gone"])
        self.assertEqual(archived_list["total"], 1)

    def test_archived_link_delete_without_permanent_flag_keeps_row(self):
        self.client.force_login(self.user)
        link = ShortLink.objects.create(
            alias="still-here", owner=self.user, original_url="https://example.com/x"
        )
        self.assertEqual(self.client.delete(f"/api/links/{link.pk}/").status_code, 200)

        response = self.client.delete(f"/api/links/{link.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["message"], "This link is already archived.")
        self.assertTrue(ShortLink.objects.filter(pk=link.pk).exists())

    def test_permanent_delete_removes_link_its_clicks_and_search_hits(self):
        self.client.force_login(self.user)
        link = ShortLink.objects.create(
            alias="permanent-me", owner=self.user, original_url="https://example.com/permanent"
        )
        self.client.get("/permanent-me/", HTTP_USER_AGENT=CHROME)
        self.client.get("/permanent-me/", HTTP_USER_AGENT=CHROME)
        link.refresh_from_db()
        self.assertEqual(link.clicks_count, 2)
        self.assertEqual(ClickEvent.objects.filter(link=link).count(), 2)

        self.client.delete(f"/api/links/{link.pk}/")
        response = self.client.delete(f"/api/links/{link.pk}/?permanent=true")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["message"], "Link deleted permanently.")
        self.assertFalse(ShortLink.objects.filter(pk=link.pk).exists())
        self.assertEqual(ClickEvent.objects.filter(link_id=link.pk).count(), 0)

        all_links = self.client.get("/api/links/").json()["data"]
        self.assertEqual(all_links["total"], 0)
        self.assertEqual(all_links["counts"]["all"], 0)
        self.assertEqual(all_links["counts"]["archived"], 0)

        archived = self.client.get("/api/links/?status=archived").json()["data"]
        self.assertEqual(archived["total"], 0)
        self.assertEqual(archived["counts"]["archived"], 0)

        search = self.client.get("/api/links/?q=permanent-me").json()["data"]
        self.assertEqual(search["total"], 0)

        dashboard = self.client.get("/dashboard/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.context["counts"]["total"], 0)

    def test_permanent_delete_is_owner_scoped(self):
        other = User.objects.create_user(
            username="stranger", email="stranger@example.com", password=PASSWORD, email_verified=True
        )
        link = ShortLink.objects.create(
            alias="not-yours", owner=other, original_url="https://example.com/yours"
        )
        self.client.force_login(self.user)
        response = self.client.delete(f"/api/links/{link.pk}/?permanent=true")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(ShortLink.objects.filter(pk=link.pk).exists())

    def test_restore_puts_link_back_in_all_links(self):
        self.client.force_login(self.user)
        link = ShortLink.objects.create(
            alias="bring-back",
            owner=self.user,
            original_url="https://example.com/back",
            description="Bring back",
        )
        self.client.get("/bring-back/", HTTP_USER_AGENT=CHROME)
        self.client.delete(f"/api/links/{link.pk}/")

        response = self.client.post(f"/api/links/{link.pk}/restore/")
        self.assertEqual(response.status_code, 200)
        link.refresh_from_db()
        self.assertEqual(link.status, "active")
        self.assertIsNone(link.archived_at)
        self.assertEqual(link.original_url, "https://example.com/back")
        self.assertEqual(link.description, "Bring back")
        self.assertEqual(link.clicks_count, 1)

        listing = self.client.get("/api/links/").json()["data"]
        self.assertEqual([item["alias"] for item in listing["items"]], ["bring-back"])
        self.assertEqual(listing["counts"]["all"], 1)
        self.assertEqual(listing["counts"]["archived"], 0)

    def test_search_and_pagination_ignore_archived_links(self):
        self.client.force_login(self.user)
        for index in range(6):
            ShortLink.objects.create(
                alias=f"page-{index}",
                owner=self.user,
                original_url=f"https://example.com/page/{index}",
            )
        archived = ShortLink.objects.get(alias="page-0")
        self.client.delete(f"/api/links/{archived.pk}/")

        listing = self.client.get("/api/links/?per_page=5").json()["data"]
        self.assertEqual(listing["total"], 5)
        self.assertEqual(len(listing["items"]), 5)
        self.assertNotIn("page-0", [item["alias"] for item in listing["items"]])
        self.assertEqual(listing["pages"], 1)

        search = self.client.get("/api/links/?q=page-0").json()["data"]
        self.assertEqual(search["total"], 0)
        self.assertEqual(search["counts"]["archived"], 1)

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
            username="clicker", email="clicker@example.com", password=PASSWORD, email_verified=True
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
            username="stats", email="stats@example.com", password=PASSWORD, email_verified=True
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
            username="nosy", email="nosy@example.com", password=PASSWORD, email_verified=True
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
