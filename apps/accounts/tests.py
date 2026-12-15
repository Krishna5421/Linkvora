"""Authentication, guest migration, OTP verification and preference tests."""

import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.links.models import ShortLink

from .models import EmailOTP

User = get_user_model()

PASSWORD = "Sup3rSecret!23"

EMAIL_TEST_SETTINGS = dict(
    EMAIL_DELIVERY="django",
    # Never let a developer's .env key reach the real Brevo API from tests.
    BREVO_API_KEY="",
    EMAIL_CONFIGURED=True,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="Linkvora <no-reply@linkvora.test>",
    SUPPORT_EMAIL="help@linkvora.test",
    SITE_URL="https://linkvora.test",
    CANONICAL_URL="https://linkvora.test",
    EMAIL_REPLY_TO="help@linkvora.test",
)

OTP_SUBJECTS = (
    "Verify your Linkvora email",
    "Confirm your new Linkvora email",
)


def extract_code(message):
    match = re.search(r"\b(\d{6})\b", message.body)
    if not match:
        raise AssertionError("No 6-digit code in email body")
    return match.group(1)


def latest_otp_message():
    for message in reversed(mail.outbox):
        if message.subject in OTP_SUBJECTS:
            return message
    raise AssertionError("No OTP email was sent")


def code_payload(code):
    return {f"digit{index}": digit for index, digit in enumerate(code, start=1)}


def wrong_code_for(code):
    return "000000" if code != "000000" else "111111"


def register_payload(email="ada@example.com", username="ada", full_name="Ada Lovelace"):
    return {
        "full_name": full_name,
        "username": username,
        "email": email,
        "password1": PASSWORD,
        "password2": PASSWORD,
        "terms": "on",
    }


@override_settings(**EMAIL_TEST_SETTINGS)
class RegistrationTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox = []

    def register(self, **overrides):
        payload = register_payload()
        payload.update(overrides)
        return self.client.post(reverse("accounts:register"), payload)

    def test_registration_creates_unverified_user_sends_otp_and_logs_in(self):
        response = self.register()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("accounts:verify_otp"))
        user = User.objects.get(username="ada")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(user.email_verified)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

        # Only the OTP email is sent at registration; welcome waits for verification.
        subjects = [message.subject for message in mail.outbox]
        self.assertEqual(subjects, ["Verify your Linkvora email"])
        message = mail.outbox[0]
        self.assertEqual(message.to, ["ada@example.com"])
        code = extract_code(message)

        record = EmailOTP.objects.get(user=user, purpose=EmailOTP.PURPOSE_REGISTER)
        self.assertEqual(record.email, "ada@example.com")
        self.assertNotEqual(record.code_hash, code)
        self.assertNotIn(code, record.code_hash)
        self.assertTrue(check_password(code, record.code_hash))
        ttl = (record.expires_at - record.created_at).total_seconds()
        self.assertAlmostEqual(ttl, 600, delta=5)

        # The code never appears in the page or in a URL.
        page = self.client.get(reverse("accounts:verify_otp"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'name="digit1"')
        self.assertNotContains(page, code)
        self.assertNotIn(code, response["Location"])

    def test_unverified_user_is_blocked_from_dashboard_and_api(self):
        self.register()

        dashboard = self.client.get(reverse("links:dashboard"))
        self.assertEqual(dashboard.status_code, 302)
        self.assertEqual(dashboard["Location"], reverse("accounts:verify_otp"))

        api = self.client.post(
            "/api/links/", {"url": "https://example.com/x"}, content_type="application/json"
        )
        self.assertEqual(api.status_code, 403)
        self.assertFalse(api.json()["success"])

    def test_verify_correct_code_activates_account_and_welcome_email(self):
        self.register()
        code = extract_code(latest_otp_message())
        user = User.objects.get(username="ada")

        response = self.client.post(reverse("accounts:verify_otp"), code_payload(code))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/dashboard/?welcome=1")

        user.refresh_from_db()
        self.assertTrue(user.email_verified)
        self.assertIsNotNone(user.email_verified_at)
        record = EmailOTP.objects.get(user=user, purpose=EmailOTP.PURPOSE_REGISTER)
        self.assertIsNotNone(record.consumed_at)
        subjects = [message.subject for message in mail.outbox]
        self.assertIn("Welcome to Linkvora", subjects)

        # Verified accounts reach the dashboard, and the used code stays dead.
        self.assertEqual(self.client.get(reverse("links:dashboard")).status_code, 200)
        self.assertEqual(
            self.client.post(reverse("accounts:verify_otp"), code_payload(code))["Location"],
            reverse("links:dashboard"),
        )

    def test_wrong_code_locks_after_five_attempts(self):
        self.register()
        code = extract_code(latest_otp_message())
        wrong = wrong_code_for(code)

        for _ in range(5):
            response = self.client.post(reverse("accounts:verify_otp"), code_payload(wrong))
            self.assertEqual(response.status_code, 302)

        user = User.objects.get(username="ada")
        self.assertFalse(user.email_verified)
        record = EmailOTP.objects.get(user=user, purpose=EmailOTP.PURPOSE_REGISTER)
        self.assertEqual(record.attempts, 5)
        self.assertIsNotNone(record.consumed_at)

        # The correct code no longer works after the lock.
        self.client.post(reverse("accounts:verify_otp"), code_payload(code))
        user.refresh_from_db()
        self.assertFalse(user.email_verified)

    def test_expired_code_is_rejected(self):
        self.register()
        code = extract_code(latest_otp_message())
        record = EmailOTP.objects.filter(purpose=EmailOTP.PURPOSE_REGISTER).latest("created_at")
        EmailOTP.objects.filter(pk=record.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )

        self.client.post(reverse("accounts:verify_otp"), code_payload(code))
        user = User.objects.get(username="ada")
        self.assertFalse(user.email_verified)
        record.refresh_from_db()
        self.assertIsNotNone(record.consumed_at)

    def test_resend_cooldown_and_new_code_invalidates_old_code(self):
        self.register()
        first = EmailOTP.objects.get(purpose=EmailOTP.PURPOSE_REGISTER)
        first_code = extract_code(latest_otp_message())

        # Immediate resend is blocked by the 60-second cooldown.
        self.client.post(reverse("accounts:resend_otp"))
        self.assertEqual(len(mail.outbox), 1)

        EmailOTP.objects.filter(pk=first.pk).update(
            created_at=timezone.now() - timedelta(seconds=61)
        )
        self.client.post(reverse("accounts:resend_otp"))
        self.assertEqual(len(mail.outbox), 2)
        first.refresh_from_db()
        self.assertIsNotNone(first.consumed_at)
        second_code = extract_code(latest_otp_message())

        # The old code must not verify the account any more.
        self.client.post(reverse("accounts:verify_otp"), code_payload(first_code))
        self.assertFalse(User.objects.get(username="ada").email_verified)

        self.client.post(reverse("accounts:verify_otp"), code_payload(second_code))
        self.assertTrue(User.objects.get(username="ada").email_verified)

    def test_change_email_before_verification_sends_code_to_new_address(self):
        self.register()
        old_code = extract_code(latest_otp_message())

        response = self.client.post(
            reverse("accounts:change_email"), {"email": "ada.new@example.com"}
        )
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username="ada")
        self.assertEqual(user.email, "ada.new@example.com")
        self.assertEqual(latest_otp_message().to, ["ada.new@example.com"])

        self.client.post(reverse("accounts:verify_otp"), code_payload(old_code))
        self.assertFalse(User.objects.get(username="ada").email_verified)
        new_code = extract_code(latest_otp_message())
        self.client.post(reverse("accounts:verify_otp"), code_payload(new_code))
        self.assertTrue(User.objects.get(username="ada").email_verified)

    def test_duplicate_email_is_rejected(self):
        User.objects.create_user(
            username="one", email="one@example.com", password=PASSWORD, email_verified=True
        )
        response = self.register(email="one@example.com", username="two", full_name="Two")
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

        response = self.register(
            email="guest@example.com", username="guestowner", full_name="Guest Owner"
        )
        self.assertEqual(response.status_code, 302)
        guest_link.refresh_from_db()
        self.assertIsNotNone(guest_link.owner)
        self.assertEqual(guest_link.owner.username, "guestowner")


class LoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="grace",
            email="grace@example.com",
            password=PASSWORD,
            email_verified=True,
        )

    def test_login_with_email(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "grace@example.com", "password": PASSWORD},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)
        self.assertEqual(response["Location"], "/dashboard/")

    def test_login_with_username(self):
        self.client.post(
            reverse("accounts:login"), {"identifier": "grace", "password": PASSWORD}
        )
        self.assertIn("_auth_user_id", self.client.session)

    def test_verified_login_does_not_send_otp(self):
        with override_settings(**EMAIL_TEST_SETTINGS):
            mail.outbox = []
            self.client.post(
                reverse("accounts:login"),
                {"identifier": "grace@example.com", "password": PASSWORD},
            )
            self.assertEqual(len(mail.outbox), 0)

    def test_login_form_is_email_and_password_only(self):
        page = self.client.get(reverse("accounts:login"))
        self.assertContains(page, 'name="identifier"')
        self.assertContains(page, 'name="password"')
        self.assertNotContains(page, 'name="otp"')
        self.assertNotContains(page, 'name="digit1"')

    def test_invalid_credentials_show_error(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "grace", "password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "match an account")

    def test_unknown_and_wrong_password_give_the_same_message(self):
        known = self.client.post(
            reverse("accounts:login"),
            {"identifier": "grace", "password": "wrong-password"},
        )
        unknown = self.client.post(
            reverse("accounts:login"),
            {"identifier": "nobody@example.com", "password": "wrong-password"},
        )
        self.assertEqual(known.status_code, 200)
        self.assertEqual(unknown.status_code, 200)
        self.assertContains(known, "Those details don&#x27;t match an account")
        self.assertContains(unknown, "Those details don&#x27;t match an account")

    def test_logout(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("accounts:logout"))
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)


@override_settings(**EMAIL_TEST_SETTINGS)
class UnverifiedAccountTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox = []

    def test_existing_unverified_account_must_verify_and_keeps_data(self):
        user = User.objects.create_user(
            username="legacy", email="legacy@example.com", password=PASSWORD
        )
        link = ShortLink.objects.create(
            alias="legacy-link", owner=user, original_url="https://example.com/legacy"
        )

        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "legacy@example.com", "password": PASSWORD},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("accounts:verify_otp"))
        self.assertEqual(User.objects.filter(email="legacy@example.com").count(), 1)
        self.assertEqual(latest_otp_message().to, ["legacy@example.com"])

        code = extract_code(latest_otp_message())
        self.client.post(reverse("accounts:verify_otp"), code_payload(code))
        user.refresh_from_db()
        self.assertTrue(user.email_verified)
        link.refresh_from_db()
        self.assertEqual(link.owner_id, user.pk)

        # After verification, future logins go straight in without OTP.
        self.client.post(reverse("accounts:logout"))
        before = len(mail.outbox)
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "legacy@example.com", "password": PASSWORD},
        )
        self.assertEqual(response["Location"], "/dashboard/")
        self.assertEqual(len(mail.outbox), before)

    def test_verify_and_resend_require_login(self):
        verify_page = self.client.get(reverse("accounts:verify_otp"))
        self.assertEqual(verify_page.status_code, 302)
        self.assertIn(reverse("accounts:login"), verify_page["Location"])

        resend = self.client.post(reverse("accounts:resend_otp"))
        self.assertEqual(resend.status_code, 302)
        self.assertIn(reverse("accounts:login"), resend["Location"])

    def test_resend_response_does_not_include_email_address(self):
        user = User.objects.create_user(
            username="quiet", email="quiet@example.com", password=PASSWORD
        )
        self.client.force_login(user)
        response = self.client.post(reverse("accounts:resend_otp"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "quiet@example.com")


@override_settings(**EMAIL_TEST_SETTINGS)
class EmailChangeTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox = []
        self.user = User.objects.create_user(
            username="grace",
            email="grace@example.com",
            password=PASSWORD,
            email_verified=True,
        )
        self.client.force_login(self.user)

    def request_change(self, new_email="grace.new@example.com"):
        return self.client.post(
            reverse("accounts:profile"),
            {
                "full_name": "Grace Hopper",
                "username": "grace",
                "email": new_email,
                "bio": "",
            },
        )

    def test_request_sends_code_to_new_email_and_notice_to_old(self):
        response = self.request_change()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("accounts:verify_email_change"))

        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "grace@example.com")
        self.assertEqual(self.user.pending_email, "grace.new@example.com")
        self.assertIsNotNone(self.user.pending_email_requested_at)

        self.assertEqual(len(mail.outbox), 2)
        by_to = {message.to[0]: message for message in mail.outbox}
        self.assertIn("grace@example.com", by_to)
        self.assertIn("grace.new@example.com", by_to)
        request_notice = by_to["grace@example.com"]
        otp_message = by_to["grace.new@example.com"]
        self.assertIn("Email change requested", request_notice.subject)
        self.assertIn("grace.new@example.com", request_notice.body)
        self.assertIsNone(re.search(r"\b\d{6}\b", request_notice.body))
        code = extract_code(otp_message)

        # Pending state shows on the profile and code page; no verification badge.
        profile_page = self.client.get(reverse("accounts:profile"))
        self.assertContains(profile_page, "Pending email change")
        self.assertContains(profile_page, "gr***@example.com")
        self.assertNotContains(profile_page, "Email verified")
        self.assertNotContains(profile_page, "Email unverified")

        verify_page = self.client.get(reverse("accounts:verify_email_change"))
        self.assertEqual(verify_page.status_code, 200)
        self.assertContains(verify_page, "grace.new@example.com")
        self.assertNotContains(verify_page, code)

    def test_verify_updates_email_and_sends_confirmation_and_security_notice(self):
        self.request_change()
        code = extract_code(latest_otp_message())

        response = self.client.post(
            reverse("accounts:verify_email_change"), code_payload(code)
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("accounts:profile"))

        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "grace.new@example.com")
        self.assertIsNone(self.user.pending_email)
        self.assertIsNone(self.user.pending_email_requested_at)
        self.assertTrue(self.user.email_verified)

        self.assertEqual(len(mail.outbox), 4)
        subjects = [message.subject for message in mail.outbox]
        self.assertEqual(
            subjects,
            [
                "Email change requested for your Linkvora account",
                "Confirm your new Linkvora email",
                "Your Linkvora email address was updated",
                "The email address on your Linkvora account changed",
            ],
        )
        self.assertEqual(mail.outbox[0].to, ["grace@example.com"])
        self.assertEqual(mail.outbox[1].to, ["grace.new@example.com"])
        self.assertEqual(mail.outbox[2].to, ["grace.new@example.com"])
        self.assertEqual(mail.outbox[3].to, ["grace@example.com"])
        self.assertIn("grace.new@example.com", mail.outbox[3].body)

        # The new address signs in; the old one no longer resolves.
        self.client.post(reverse("accounts:logout"))
        old_login = self.client.post(
            reverse("accounts:login"),
            {"identifier": "grace@example.com", "password": PASSWORD},
        )
        self.assertEqual(old_login.status_code, 200)
        self.assertContains(old_login, "match an account")

        before = len(mail.outbox)
        new_login = self.client.post(
            reverse("accounts:login"),
            {"identifier": "grace.new@example.com", "password": PASSWORD},
        )
        self.assertEqual(new_login["Location"], "/dashboard/")
        self.assertEqual(len(mail.outbox), before)

    def test_wrong_code_does_not_change_email(self):
        self.request_change()
        code = extract_code(latest_otp_message())
        wrong = wrong_code_for(code)

        self.client.post(reverse("accounts:verify_email_change"), code_payload(wrong))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "grace@example.com")
        self.assertEqual(self.user.pending_email, "grace.new@example.com")

    def test_old_email_stays_active_while_change_is_pending(self):
        self.request_change()
        self.client.post(reverse("accounts:logout"))
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "grace@example.com", "password": PASSWORD},
        )
        self.assertEqual(response["Location"], "/dashboard/")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "grace@example.com")
        self.assertEqual(self.user.pending_email, "grace.new@example.com")

    def test_cancel_email_change_clears_pending_and_invalidates_code(self):
        self.request_change()
        code = extract_code(latest_otp_message())

        response = self.client.post(reverse("accounts:cancel_email_change"))
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "grace@example.com")
        self.assertIsNone(self.user.pending_email)
        self.assertFalse(
            EmailOTP.objects.filter(
                user=self.user,
                purpose=EmailOTP.PURPOSE_EMAIL_CHANGE,
                consumed_at__isnull=True,
            ).exists()
        )

        verify_page = self.client.get(reverse("accounts:verify_email_change"))
        self.assertEqual(verify_page.status_code, 302)
        self.client.post(reverse("accounts:verify_email_change"), code_payload(code))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "grace@example.com")

    def test_resend_cooldown_and_new_code_invalidates_old_code(self):
        self.request_change()
        first = EmailOTP.objects.get(purpose=EmailOTP.PURPOSE_EMAIL_CHANGE)
        first_code = extract_code(latest_otp_message())

        self.client.post(reverse("accounts:resend_email_change"))
        self.assertEqual(len(mail.outbox), 2)

        EmailOTP.objects.filter(pk=first.pk).update(
            created_at=timezone.now() - timedelta(seconds=61)
        )
        self.client.post(reverse("accounts:resend_email_change"))
        self.assertEqual(len(mail.outbox), 3)
        first.refresh_from_db()
        self.assertIsNotNone(first.consumed_at)
        second_code = extract_code(latest_otp_message())

        self.client.post(reverse("accounts:verify_email_change"), code_payload(first_code))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "grace@example.com")

        self.client.post(reverse("accounts:verify_email_change"), code_payload(second_code))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "grace.new@example.com")

    def test_duplicate_primary_or_pending_email_is_rejected(self):
        other = User.objects.create_user(
            username="other",
            email="taken@example.com",
            password=PASSWORD,
            email_verified=True,
        )
        User.objects.create_user(
            username="waiting",
            email="waiting@example.com",
            password=PASSWORD,
            email_verified=True,
        )
        User.objects.filter(username="waiting").update(pending_email="reserved@example.com")

        taken = self.request_change("taken@example.com")
        self.assertEqual(taken.status_code, 200)
        self.assertContains(taken, "already uses this email", status_code=200)

        reserved = self.request_change("reserved@example.com")
        self.assertEqual(reserved.status_code, 200)
        self.assertContains(reserved, "waiting for verification", status_code=200)

        self.user.refresh_from_db()
        self.assertIsNone(self.user.pending_email)
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(User.objects.filter(pk=other.pk).exists())


class ProfileAndSecurityPageTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox = []
        self.user = User.objects.create_user(
            username="lin",
            email="lin@example.com",
            password=PASSWORD,
            email_verified=True,
        )
        self.client.force_login(self.user)

    def test_profile_page_has_horizontal_details_and_no_verification_badge(self):
        response = self.client.get(reverse("accounts:profile"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "profile-header")
        self.assertContains(response, "Joined")
        self.assertContains(response, "Last seen")
        self.assertContains(response, "Bio page")
        self.assertContains(response, "Save changes")
        self.assertNotContains(response, "Email verified")
        self.assertNotContains(response, "Email unverified")

    def test_security_page_has_no_verification_badge(self):
        response = self.client.get(reverse("accounts:security"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Email address")
        self.assertNotContains(response, "Email unverified")
        self.assertNotContains(response, ">Verified<")

    def test_profile_update_keeps_email_and_does_not_send_otp(self):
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
        self.assertEqual(self.user.email, "lin@example.com")
        self.assertEqual(len(mail.outbox), 0)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    EMAIL_DELIVERY="django",
    EMAIL_CONFIGURED=True,
    BREVO_API_KEY="",
)
class PasswordResetTests(TestCase):
    def test_reset_email_is_sent_without_revealing_account(self):
        User.objects.create_user(
            username="alan", email="alan@example.com", password=PASSWORD, email_verified=True
        )

        known = self.client.post(reverse("accounts:password_reset"), {"email": "alan@example.com"})
        unknown = self.client.post(reverse("accounts:password_reset"), {"email": "nobody@example.com"})

        self.assertEqual(known.status_code, 302)
        self.assertEqual(unknown.status_code, 302)
        self.assertEqual(known["Location"], unknown["Location"])
        self.assertEqual(len(mail.outbox), 1)


class PreferenceTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="lin",
            email="lin@example.com",
            password=PASSWORD,
            email_verified=True,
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
