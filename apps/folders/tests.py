"""Folder organisation tests."""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from apps.links.models import ShortLink

from .models import Folder

User = get_user_model()
PASSWORD = "Sup3rSecret!23"


class FolderTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="folders", email="folders@example.com", password=PASSWORD, email_verified=True
        )
        self.client.force_login(self.user)

    def test_create_and_list_folder(self):
        response = self.client.post(
            "/api/folders/", {"name": "Campaigns", "color": "#27D9F2"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 201)
        listing = self.client.get("/api/folders/")
        self.assertEqual(listing.json()["data"]["items"][0]["name"], "Campaigns")

    def test_duplicate_folder_name_is_rejected(self):
        Folder.objects.create(owner=self.user, name="Launch")
        response = self.client.post(
            "/api/folders/", {"name": "Launch"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("folder", response.json()["message"].lower())

    def test_deleting_folder_keeps_links(self):
        folder = Folder.objects.create(owner=self.user, name="Keep")
        link = ShortLink.objects.create(
            alias="kept", owner=self.user, original_url="https://example.com/k", folder=folder
        )
        response = self.client.delete(f"/api/folders/{folder.pk}/")
        self.assertEqual(response.status_code, 200)
        link.refresh_from_db()
        self.assertIsNone(link.folder)
        self.assertTrue(ShortLink.objects.filter(pk=link.pk).exists())

    def test_cannot_delete_another_users_folder(self):
        other = User.objects.create_user(
            username="otherfolder", email="otherfolder@example.com", password=PASSWORD, email_verified=True
        )
        folder = Folder.objects.create(owner=other, name="Private")
        response = self.client.delete(f"/api/folders/{folder.pk}/")
        self.assertEqual(response.status_code, 404)
