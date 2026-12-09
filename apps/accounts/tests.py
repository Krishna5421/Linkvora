"""Authentication, guest migration and preference tests."""

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.links.models import ShortLink

User = get_user_model()

PASSWORD = "Sup3rSecret!23"


class RegistrationTests(TestCase):
    def test_registration_creates_user_and_logs_in(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "full_name": "Ada Lovelace",
                "username": "ada",
                "email": "ada@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "terms": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username="ada")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_duplicate_email_is_rejected(self):
        User.objects.create_user(username="one", email="one@example.com", password=PASSWORD)
        response = self.client.post(
            reverse("accounts:register"),
            {
                "full_name": "Two",
                "username": "two",
                "email": "one@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "terms": "on",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already", status_code=200)
        self.assertFalse(User.objects.filter(username="two").exists())

    def test_guest_links_are_migrated_on_registration(self):
        # Create the guest link through the public API so the guest session is real.
        self.client.post(
            "/api/links/",
            {"url": "https://example.com/guest"},
            content_type="application/json",
        )
        guest_link = ShortLink.objects.get(original_url="https://example.com/guest")
        self.assertIsNone(guest_link.owner)

        response = self.client.post(
            reverse("accounts:register"),
            {
                "full_name": "Guest Owner",
                "username": "guestowner",
                "email": "guest@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "terms": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        guest_link.refresh_from_db()
        self.assertIsNotNone(guest_link.owner)
        self.assertEqual(guest_link.owner.username, "guestowner")


class LoginTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="grace", email="grace@example.com", password=PASSWORD
        )

    def test_login_with_email(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "grace@example.com", "password": PASSWORD},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_login_with_username(self):
        self.client.post(
            reverse("accounts:login"), {"identifier": "grace", "password": PASSWORD}
        )
        self.assertIn("_auth_user_id", self.client.session)

    def test_invalid_credentials_show_error(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "grace", "password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "match an account")

    def test_logout(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("accounts:logout"))
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    EMAIL_DELIVERY="django",
    EMAIL_CONFIGURED=True,
    BREVO_API_KEY="",
)
class PasswordResetTests(TestCase):
    def test_reset_email_is_sent_without_revealing_account(self):
        User.objects.create_user(username="alan", email="alan@example.com", password=PASSWORD)

        known = self.client.post(reverse("accounts:password_reset"), {"email": "alan@example.com"})
        unknown = self.client.post(reverse("accounts:password_reset"), {"email": "nobody@example.com"})

        self.assertEqual(known.status_code, 302)
        self.assertEqual(unknown.status_code, 302)
        self.assertEqual(known["Location"], unknown["Location"])
        self.assertEqual(len(mail.outbox), 1)


class PreferenceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="lin", email="lin@example.com", password=PASSWORD
        )
        self.client.force_login(self.user)

    def test_theme_preference_persists(self):
        response = self.client.post(
            "/api/accounts/preferences/", {"theme": "light"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.theme_preference, "light")

    def test_invalid_theme_is_rejected(self):
        response = self.client.post(
            "/api/accounts/preferences/", {"theme": "neon"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["success"])

    def test_profile_update(self):
        response = self.client.post(
            reverse("accounts:profile"),
            {
                "full_name": "Lin Updated",
                "username": "lin",
                "email": "lin@example.com",
                "bio": "Hello there.",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Lin Updated")
