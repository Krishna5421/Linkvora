"""Owner-only administration: access, privacy, account management and overview."""

from io import StringIO

from django.contrib import admin
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from apps.accounts.models import EmailOTP, User
from apps.analytics.models import ClickEvent
from apps.biopages.models import BioLink, BioPage
from apps.campaigns.models import Campaign
from apps.core.models import Activity, AuditLog, GuestSession, ReportedLink
from apps.folders.models import Folder
from apps.links.models import ShortLink
from apps.notifications.models import Notification, NotificationPreference
from apps.qrcodes.models import QRCode

PASSWORD = "OwnerAdmin!23"
ALIAS = "secret-alias"
DESTINATION = "https://example.com/private-destination"
PRIVATE_MODELS = (
    ShortLink,
    ClickEvent,
    QRCode,
    Folder,
    Campaign,
    BioPage,
    BioLink,
    Notification,
    NotificationPreference,
    GuestSession,
    Activity,
    AuditLog,
    ReportedLink,
    EmailOTP,
)


class AdminTestBase(TestCase):
    def setUp(self):
        cache.clear()
        self.superuser = User.objects.create_superuser(
            username="owneradmin", email="owneradmin@example.com", password=PASSWORD
        )
        self.alice = User.objects.create_user(
            username="alice",
            email="alice@example.com",
            password=PASSWORD,
            full_name="Alice Private",
            email_verified=True,
            last_login_ip="203.0.113.9",
            pending_email="alice.new@example.com",
        )
        self.alice.last_login = timezone.now()
        self.alice.save(update_fields=["last_login"])
        self.bob = User.objects.create_user(
            username="bob", email="bob@example.com", password=PASSWORD, is_active=False
        )
        self.staff = User.objects.create_user(
            username="ops", email="ops@example.com", password=PASSWORD, is_staff=True, email_verified=True
        )
        self.link = ShortLink.objects.create(
            alias=ALIAS, owner=self.alice, original_url=DESTINATION
        )


class AdminAccessTests(AdminTestBase):
    def test_superuser_can_open_admin(self):
        self.client.force_login(self.superuser)
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Website overview")
        self.assertEqual(self.client.get(reverse("admin:accounts_user_changelist")).status_code, 200)

    def test_regular_user_cannot_reach_admin_or_private_pages(self):
        self.client.force_login(self.alice)
        for path in (
            "/admin/",
            reverse("admin:accounts_user_changelist"),
            reverse("admin:accounts_user_change", args=[self.bob.pk]),
            "/admin/links/shortlink/",
            "/admin-panel/",
            "/admin-panel/links/",
            "/admin-panel/users/",
        ):
            response = self.client.get(path)
            self.assertNotIn(response.status_code, (200, 403), msg=path)
            self.assertEqual(self.client.post(path, {}).status_code in (200, 405), False)
        followed = self.client.get("/admin-panel/links/", follow=True)
        self.assertNotContains(followed, ALIAS)
        self.assertNotContains(followed, DESTINATION)

    def test_staff_without_superuser_cannot_reach_admin(self):
        self.client.force_login(self.staff)
        for path in (
            "/admin/",
            reverse("admin:accounts_user_changelist"),
            reverse("admin:accounts_user_change", args=[self.bob.pk]),
        ):
            self.assertEqual(self.client.get(path).status_code, 302, msg=path)
        response = self.client.post(
            reverse("admin:accounts_user_changelist"),
            {"action": "deactivate_accounts", "_selected_action": [self.alice.pk]},
        )
        self.assertEqual(response.status_code, 302)
        self.alice.refresh_from_db()
        self.assertTrue(self.alice.is_active)

    def test_superuser_can_log_in_through_admin_form(self):
        client = Client()
        response = client.post(
            reverse("admin:login"),
            {"username": "owneradmin", "password": PASSWORD, "next": "/admin/"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/admin/")
        self.assertEqual(client.get("/admin/").status_code, 200)

    def test_admin_login_rejects_non_superusers(self):
        for username in ("alice", "ops"):
            with self.subTest(username=username):
                client = Client()
                response = client.post(
                    reverse("admin:login"),
                    {"username": username, "password": PASSWORD, "next": "/admin/"},
                )
                self.assertEqual(response.status_code, 200)
                self.assertFalse(response.wsgi_request.user.is_authenticated)
                self.assertEqual(client.get("/admin/").status_code, 302)

    def test_old_admin_paths_only_redirect(self):
        self.client.force_login(self.superuser)
        for path in ("/admin-panel/", "/admin-panel/links/", "/django-admin/"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 302, msg=path)
            self.assertEqual(response["Location"], "/admin/")

    def test_private_models_are_not_registered_or_routable(self):
        registered = set(admin.site._registry)
        for model in PRIVATE_MODELS:
            self.assertNotIn(model, registered)
        self.assertEqual(
            {model for model in registered if model._meta.app_label != "auth"},
            {User},
        )
        self.client.force_login(self.superuser)
        for model in PRIVATE_MODELS:
            label = f"{model._meta.app_label}_{model._meta.model_name}"
            with self.subTest(model=label):
                with self.assertRaises(NoReverseMatch):
                    reverse(f"admin:{label}_changelist")
        for path in (
            "/admin/links/shortlink/",
            "/admin/analytics/clickevent/",
            "/admin/qrcodes/qrcode/",
            "/admin/folders/folder/",
            "/admin/campaigns/campaign/",
            "/admin/biopages/biopage/",
            "/admin/notifications/notification/",
            "/admin/core/guestsession/",
            "/admin/core/reportedlink/",
        ):
            self.assertEqual(self.client.get(path).status_code, 404, msg=path)


class AdminUserManagementTests(AdminTestBase):
    def test_user_list_shows_account_fields_only(self):
        self.client.force_login(self.superuser)
        response = self.client.get(reverse("admin:accounts_user_changelist"), {"q": "alice"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "alice@example.com")
        self.assertContains(response, "email_verified")
        self.assertContains(response, "is_active")
        self.assertContains(response, "date_joined")
        self.assertContains(response, "last_login")
        self.assertNotContains(response, self.alice.password)
        self.assertNotContains(response, "Alice Private")
        self.assertNotContains(response, "203.0.113.9")
        self.assertNotContains(response, "alice.new@example.com")
        self.assertNotContains(response, ALIAS)
        self.assertNotContains(response, DESTINATION)

    def test_user_filters_by_status_and_verification(self):
        self.client.force_login(self.superuser)
        changelist = reverse("admin:accounts_user_changelist")
        inactive = self.client.get(changelist, {"is_active__exact": "0"})
        self.assertContains(inactive, "bob@example.com")
        self.assertNotContains(inactive, "alice@example.com")
        unverified = self.client.get(changelist, {"email_verified__exact": "0"})
        self.assertContains(unverified, "bob@example.com")
        self.assertNotContains(unverified, "alice@example.com")
        verified = self.client.get(changelist, {"email_verified__exact": "1"})
        self.assertContains(verified, "alice@example.com")

    def test_user_search_matches_username_and_email(self):
        self.client.force_login(self.superuser)
        changelist = reverse("admin:accounts_user_changelist")
        by_email = self.client.get(changelist, {"q": "bob@example.com"})
        self.assertContains(by_email, "bob@example.com")
        self.assertNotContains(by_email, "alice@example.com")
        by_name = self.client.get(changelist, {"q": "alice"})
        self.assertContains(by_name, "alice@example.com")
        self.assertNotContains(by_name, "bob@example.com")

    def test_change_form_hides_credentials_and_private_profile(self):
        self.client.force_login(self.superuser)
        response = self.client.get(
            reverse("admin:accounts_user_change", args=[self.alice.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "alice@example.com")
        self.assertNotContains(response, self.alice.password)
        self.assertNotContains(response, 'name="password"')
        self.assertNotContains(response, "Alice Private")
        self.assertNotContains(response, "203.0.113.9")
        self.assertNotContains(response, "alice.new@example.com")
        self.assertNotContains(response, 'name="last_seen_at"')
        self.assertNotContains(response, 'name="full_name"')

    def test_deactivate_and_activate_action(self):
        self.client.force_login(self.superuser)
        changelist = reverse("admin:accounts_user_changelist")
        response = self.client.post(
            changelist,
            {
                "action": "deactivate_accounts",
                "_selected_action": [self.alice.pk],
                "select_across": "0",
                "index": "0",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.alice.refresh_from_db()
        self.assertFalse(self.alice.is_active)
        # Account data and the public redirect are untouched.
        self.assertTrue(ShortLink.objects.filter(pk=self.link.pk).exists())
        self.assertEqual(self.client.get(f"/{ALIAS}/").status_code, 302)

        response = self.client.post(
            changelist,
            {
                "action": "activate_accounts",
                "_selected_action": [self.alice.pk],
                "select_across": "0",
                "index": "0",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.alice.refresh_from_db()
        self.assertTrue(self.alice.is_active)

    def test_superuser_accounts_are_protected_from_deactivation(self):
        self.client.force_login(self.superuser)
        changelist = reverse("admin:accounts_user_changelist")
        self.client.post(
            changelist,
            {
                "action": "deactivate_accounts",
                "_selected_action": [self.superuser.pk],
                "select_across": "0",
                "index": "0",
            },
        )
        self.superuser.refresh_from_db()
        self.assertTrue(self.superuser.is_active)
        self.assertTrue(self.superuser.is_superuser)

    def test_self_edit_keeps_owner_access(self):
        self.client.force_login(self.superuser)
        response = self.client.post(
            reverse("admin:accounts_user_change", args=[self.superuser.pk]),
            {"email_verified": "on"},
        )
        self.assertEqual(response.status_code, 302)
        self.superuser.refresh_from_db()
        self.assertTrue(self.superuser.is_active)
        self.assertTrue(self.superuser.is_staff)
        self.assertTrue(self.superuser.is_superuser)

    def test_accounts_cannot_be_deleted_from_admin(self):
        self.client.force_login(self.superuser)
        changelist = reverse("admin:accounts_user_changelist")
        response = self.client.post(
            changelist,
            {
                "action": "delete_selected",
                "_selected_action": [self.alice.pk],
                "select_across": "0",
                "index": "0",
            },
        )
        self.assertIn(response.status_code, (200, 302))
        self.assertTrue(User.objects.filter(pk=self.alice.pk).exists())


class AdminOverviewTests(AdminTestBase):
    def setUp(self):
        super().setUp()
        ClickEvent.objects.create(link=self.link, is_bot=False)
        ClickEvent.objects.create(link=self.link, is_bot=False)
        ClickEvent.objects.create(link=self.link, is_bot=True)
        Folder.objects.create(owner=self.alice, name="Private folder")
        Campaign.objects.create(owner=self.alice, name="Private campaign")
        page = BioPage.objects.create(owner=self.alice, title="Private bio")
        BioLink.objects.create(page=page, label="Private bio link", url=DESTINATION)
        QRCode.objects.create(owner=self.alice, link=self.link, name="Private QR", target_url=DESTINATION)

    def test_index_shows_only_aggregate_counts(self):
        self.client.force_login(self.superuser)
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 200)
        overview = response.context["overview"]
        self.assertEqual(overview["users_total"], 4)
        self.assertEqual(overview["users_active"], 3)
        self.assertEqual(overview["users_inactive"], 1)
        self.assertEqual(overview["links_total"], 1)
        self.assertEqual(overview["clicks_total"], 2)
        self.assertEqual(overview["folders_total"], 1)
        self.assertEqual(overview["campaigns_total"], 1)
        self.assertContains(response, "Website overview")
        self.assertNotContains(response, ALIAS)
        self.assertNotContains(response, DESTINATION)
        self.assertNotContains(response, "Private folder")
        self.assertNotContains(response, "Private campaign")
        self.assertNotContains(response, "Private bio")


class FeatureCompatibilityTests(AdminTestBase):
    def test_user_pages_still_work(self):
        BioPage.objects.create(owner=self.alice, title="Alice")
        self.client.force_login(self.alice)
        for path in (
            "/dashboard/",
            "/links/",
            "/folders/",
            "/campaigns/",
            "/analytics/",
            "/qr/",
            "/bio/",
        ):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, msg=path)

    @override_settings(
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
    def test_report_notification_points_to_owner_admin(self):
        mail.outbox = []
        response = self.client.post(
            "/report/",
            {"alias": ALIAS, "reason": "phishing", "message": "Bad destination"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("https://linkvora.test/admin/", mail.outbox[0].body)
        self.assertNotIn("admin-panel", mail.outbox[0].body)


class MigrationConsistencyTests(TestCase):
    def test_no_missing_migrations(self):
        output = StringIO()
        call_command(
            "makemigrations",
            check=True,
            dry_run=True,
            verbosity=0,
            stdout=output,
            stderr=output,
        )
