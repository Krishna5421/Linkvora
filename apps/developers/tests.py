"""API key, webhook validation and rate-limit tests."""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from apps.core.ratelimit import check_rate_limit

from .authentication import hash_key
from .models import APIKey, Webhook
from .services import validate_webhook_url

User = get_user_model()
PASSWORD = "Sup3rSecret!23"


class APIKeyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="dev", email="dev@example.com", password=PASSWORD
        )
        self.client.force_login(self.user)

    def test_key_is_shown_once_and_hashed(self):
        response = self.client.post("/api/keys/", {"name": "CI"}, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        raw = response.json()["data"]["raw_key"]
        key = APIKey.objects.get(user=self.user)
        self.assertTrue(raw.startswith("lv_"))
        self.assertNotEqual(key.hashed_key, raw)
        self.assertEqual(key.hashed_key, hash_key(raw))

        listing = self.client.get("/api/keys/")
        self.assertNotIn("raw_key", str(listing.json()))

    def test_revoked_key_is_rejected(self):
        response = self.client.post("/api/keys/", {"name": "Revoke me"}, content_type="application/json")
        raw = response.json()["data"]["raw_key"]
        key_id = response.json()["data"]["key"]["id"]
        self.client.delete(f"/api/keys/{key_id}/")

        self.client.logout()
        rejected = self.client.post(
            "/api/links/",
            {"url": "https://example.com/nope"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {raw}",
        )
        self.assertEqual(rejected.status_code, 403)


class WebhookSecurityTests(TestCase):
    def test_private_and_loopback_targets_are_blocked(self):
        for url in [
            "http://127.0.0.1/hook",
            "http://localhost/hook",
            "http://10.0.0.5/hook",
            "http://169.254.169.254/latest/meta-data",
            "http://192.168.1.10/hook",
            "ftp://example.com/hook",
        ]:
            ok, error = validate_webhook_url(url)
            self.assertFalse(ok, url)
            self.assertTrue(error)

    def test_public_https_endpoint_is_allowed(self):
        ok, error = validate_webhook_url("https://example.com/hooks/linkvora")
        self.assertTrue(ok, error)

    def test_webhook_requires_events_and_returns_secret(self):
        user = User.objects.create_user(username="hooks", email="hooks@example.com", password=PASSWORD)
        self.client.force_login(user)

        missing = self.client.post(
            "/api/webhooks/",
            {"name": "Hook", "url": "https://example.com/hook", "events": []},
            content_type="application/json",
        )
        self.assertEqual(missing.status_code, 400)

        created = self.client.post(
            "/api/webhooks/",
            {"name": "Hook", "url": "https://example.com/hook", "events": ["link.created"]},
            content_type="application/json",
        )
        self.assertEqual(created.status_code, 201)
        self.assertTrue(created.json()["data"]["secret"])
        hook = Webhook.objects.get(user=user)
        self.assertEqual(hook.events, ["link.created"])


class RateLimitTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_fixed_window_blocks_after_limit(self):
        first = check_rate_limit("unit-test", "identity", 2)
        second = check_rate_limit("unit-test", "identity", 2)
        third = check_rate_limit("unit-test", "identity", 2)
        self.assertTrue(first.allowed)
        self.assertTrue(second.allowed)
        self.assertFalse(third.allowed)
        self.assertEqual(third.remaining, 0)
