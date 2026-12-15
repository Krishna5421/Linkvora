"""Feature flows that write and read real rows (no page-load-only assertions)."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.biopages.models import BioLink, BioPage
from apps.core.models import ReportedLink
from apps.links.models import ShortLink
from apps.notifications.models import Notification

User = get_user_model()
PASSWORD = "FeatureFlow!23"
EMAIL_SETTINGS = dict(
    EMAIL_DELIVERY="django",
    BREVO_API_KEY="",
    EMAIL_CONFIGURED=True,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="Linkvora <no-reply@linkvora.test>",
    SUPPORT_EMAIL="help@linkvora.test",
    SITE_URL="https://linkvora.test",
    CANONICAL_URL="https://linkvora.test",
    EMAIL_REPLY_TO="help@linkvora.test",
    REPORT_NOTIFICATION_EMAIL="abuse@linkvora.test",
)


class BioPageFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="ada", email="ada@example.com", password=PASSWORD, email_verified=True
        )
        self.page = BioPage.objects.create(owner=self.user, title="Ada Lovelace")
        self.bio_link = BioLink.objects.create(
            page=self.page, label="Writing", url="https://example.com/writing", position=1
        )

    def test_public_page_lists_active_links_and_counts_clicks(self):
        hidden = BioLink.objects.create(
            page=self.page,
            label="Hidden",
            url="https://example.com/hidden",
            position=2,
            is_active=False,
        )
        page = self.client.get("/@ada/")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Writing")
        self.assertNotContains(page, "Hidden")

        response = self.client.get(f"/b/{self.bio_link.pk}/")
        self.assertRedirects(
            response, "https://example.com/writing", fetch_redirect_response=False
        )
        self.bio_link.refresh_from_db()
        self.assertEqual(self.bio_link.clicks, 1)

        hidden_response = self.client.get(f"/b/{hidden.pk}/")
        self.assertEqual(hidden_response.status_code, 404)

    def test_unpublished_page_returns_404(self):
        self.page.is_published = False
        self.page.save(update_fields=["is_published"])
        self.assertEqual(self.client.get("/@ada/").status_code, 404)


class NotificationFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="ada", email="ada@example.com", password=PASSWORD, email_verified=True
        )
        self.client.force_login(self.user)
        self.note = Notification.objects.create(user=self.user, title="Hello")

    def test_read_read_all_and_delete(self):
        read = self.client.post(f"/api/notifications/{self.note.pk}/read/")
        self.assertEqual(read.status_code, 200)
        self.note.refresh_from_db()
        self.assertTrue(self.note.is_read)

        Notification.objects.create(user=self.user, title="Second")
        all_read = self.client.post("/api/notifications/read-all/")
        self.assertEqual(all_read.status_code, 200)
        self.assertFalse(Notification.objects.filter(user=self.user, is_read=False).exists())

        deleted = self.client.delete(f"/api/notifications/{self.note.pk}/")
        self.assertEqual(deleted.status_code, 200)
        self.assertFalse(Notification.objects.filter(pk=self.note.pk).exists())

    def test_expiry_scan_creates_one_notification_per_link(self):
        ShortLink.objects.create(
            alias="soon",
            owner=self.user,
            original_url="https://example.com/soon",
            expires_at=timezone.now() + timedelta(days=2),
        )
        self.client.get("/dashboard/")
        self.client.get("/dashboard/")
        notes = Notification.objects.filter(user=self.user, kind="expiry_soon")
        self.assertEqual(notes.count(), 1)


class AdminFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.superuser = User.objects.create_superuser(
            username="owneradmin", email="owneradmin@example.com", password=PASSWORD
        )
        self.staff = User.objects.create_user(
            username="ops", email="ops@example.com", password=PASSWORD, is_staff=True, email_verified=True
        )
        self.owner = User.objects.create_user(
            username="owner", email="owner@example.com", password=PASSWORD, email_verified=True
        )
        self.link = ShortLink.objects.create(
            alias="reported", owner=self.owner, original_url="https://example.com/x"
        )

    def test_admin_is_owner_only(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.assertEqual(self.client.get("/admin/accounts/user/").status_code, 200)

    def test_private_link_pages_are_not_exposed(self):
        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get("/admin/links/shortlink/").status_code, 404)
        self.assertEqual(self.client.get("/admin/analytics/clickevent/").status_code, 404)
        self.assertEqual(self.client.get("/admin-panel/").status_code, 302)
        response = self.client.get("/admin/accounts/user/")
        self.assertNotContains(response, "https://example.com/x")
        self.assertNotContains(response, "reported")
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get("/admin/accounts/user/").status_code, 302)

    @override_settings(**EMAIL_SETTINGS)
    def test_report_creates_row_and_notifies_trust_and_safety(self):
        mail.outbox = []
        response = self.client.post(
            "/report/",
            {"alias": "reported", "reason": "phishing", "message": "Bad destination"},
        )
        self.assertEqual(response.status_code, 200)
        report = ReportedLink.objects.get(link=self.link)
        self.assertEqual(report.reason, "phishing")
        self.assertTrue(any("Abuse report" in m.subject for m in mail.outbox))
        self.assertEqual(mail.outbox[0].to, ["abuse@linkvora.test"])


@override_settings(**EMAIL_SETTINGS)
class AccountDeletionTests(TestCase):
    def test_delete_account_removes_data_and_sends_confirmation(self):
        user = User.objects.create_user(
            username="gone", email="gone@example.com", password=PASSWORD, email_verified=True
        )
        ShortLink.objects.create(alias="gone-link", owner=user, original_url="https://example.com/g")
        self.client.force_login(user)
        mail.outbox = []

        response = self.client.post(
            "/settings/security/delete/", {"password": PASSWORD, "confirm": "on"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="gone").exists())
        self.assertFalse(ShortLink.objects.filter(alias="gone-link").exists())
        self.assertTrue(any("deleted" in m.subject.lower() for m in mail.outbox))


class ToolsPageTests(TestCase):
    def test_utm_builder_and_qr_tools_render(self):
        page = self.client.get("/tools/")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'data-utm="utm_source"')
        self.assertContains(page, 'id="qr-url"')
