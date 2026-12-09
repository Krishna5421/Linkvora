"""Webhook delivery queueing for serverless deployments."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.developers.models import Webhook, WebhookDelivery
from apps.developers.services import QUEUED_NOTE, deliver, dispatch_event

User = get_user_model()


class BackgroundDeliveryQueueTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="hookuser", email="hook@example.com", password="HookPass!23"
        )
        self.hook = Webhook.objects.create(
            user=self.user,
            name="Listener",
            url="https://example.com/hook",
            secret="whsec_test",
            events=["link.clicked"],
        )

    def test_queued_delivery_is_recorded_before_the_thread_finishes(self):
        with patch("apps.developers.services.deliver") as deliver_mock:
            count = dispatch_event(self.user, "link.clicked", {"alias": "abc"}, background=True)

        self.assertEqual(count, 1)
        deliver_mock.assert_called_once()
        row = WebhookDelivery.objects.get(webhook=self.hook, event="link.clicked")
        self.assertFalse(row.success)
        self.assertEqual(row.error, QUEUED_NOTE)

    def test_delivery_reuses_the_queued_row(self):
        blocked = Webhook.objects.create(
            user=self.user,
            name="Blocked",
            url="https://127.0.0.1/hook",
            secret="whsec_test",
            events=["link.clicked"],
        )
        row = WebhookDelivery.objects.create(
            webhook=blocked, event="link.clicked", payload={"alias": "abc"}, error=QUEUED_NOTE
        )

        result = deliver(blocked, "link.clicked", {"alias": "abc"}, delivery=row)

        self.assertEqual(result.pk, row.pk)
        self.assertFalse(result.success)
        self.assertIn("public server", result.error)
        self.assertEqual(WebhookDelivery.objects.filter(webhook=blocked).count(), 1)

    def test_synchronous_delivery_creates_one_row(self):
        with patch("apps.developers.services._post", return_value=(200, "ok")):
            count = dispatch_event(self.user, "link.clicked", {"alias": "abc"})

        self.assertEqual(count, 1)
        row = WebhookDelivery.objects.get(webhook=self.hook)
        self.assertTrue(row.success)
        self.assertEqual(row.status_code, 200)
        self.assertEqual(row.error, "")
