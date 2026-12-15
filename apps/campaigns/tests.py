"""Campaign lifecycle tests."""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from apps.links.models import ShortLink

from .models import Campaign

User = get_user_model()
PASSWORD = "Sup3rSecret!23"


class CampaignTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="campaigner", email="campaigner@example.com", password=PASSWORD, email_verified=True
        )
        self.client.force_login(self.user)

    def test_create_and_update_campaign(self):
        response = self.client.post(
            "/api/campaigns/",
            {"name": "Winter", "description": "Seasonal", "status": "active"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        campaign_id = response.json()["data"]["id"]

        update = self.client.patch(
            f"/api/campaigns/{campaign_id}/",
            {"status": "paused"},
            content_type="application/json",
        )
        self.assertEqual(update.status_code, 200)
        self.assertEqual(Campaign.objects.get(pk=campaign_id).status, "paused")

    def test_end_date_before_start_is_rejected(self):
        response = self.client.post(
            "/api/campaigns/",
            {"name": "Broken", "start_date": "2026-12-10", "end_date": "2026-12-01"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_delete_campaign_keeps_links(self):
        campaign = Campaign.objects.create(owner=self.user, name="Keep links")
        link = ShortLink.objects.create(
            alias="campaignlink",
            owner=self.user,
            original_url="https://example.com/c",
            campaign=campaign,
        )
        response = self.client.delete(f"/api/campaigns/{campaign.pk}/")
        self.assertEqual(response.status_code, 200)
        link.refresh_from_db()
        self.assertIsNone(link.campaign)
        self.assertTrue(ShortLink.objects.filter(pk=link.pk).exists())

    def test_campaign_is_scoped_to_owner(self):
        other = User.objects.create_user(
            username="othercampaign", email="othercampaign@example.com", password=PASSWORD, email_verified=True
        )
        campaign = Campaign.objects.create(owner=other, name="Private")
        response = self.client.patch(
            f"/api/campaigns/{campaign.pk}/",
            {"name": "Hijacked"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)
