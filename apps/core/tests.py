"""Integration tests: email delivery, health check and account email workflows."""

import json
import os
import re
import subprocess
import sys
import urllib.error
from unittest import mock

from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.core.mailer import send_email
from apps.core.ratelimit import check_rate_limit

User = get_user_model()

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


@override_settings(**EMAIL_TEST_SETTINGS)
class MailerTests(TestCase):
    def setUp(self):
        mail.outbox = []

    def test_sends_html_and_plain_text_versions(self):
        sent = send_email(
            "welcome",
            "person@example.com",
            subject="Welcome",
            context={"display_name": "Ada", "username": "ada", "links_url": "https://linkvora.test/links/"},
        )
        self.assertTrue(sent)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["person@example.com"])
        self.assertEqual(message.from_email, "Linkvora <no-reply@linkvora.test>")
        alternatives = [content for content, mimetype in message.alternatives]
        self.assertTrue(any("<table" in body for body in alternatives))
        self.assertIn("Welcome to Linkvora", message.body)

    def test_unconfigured_delivery_reports_false_without_sending(self):
        with override_settings(
            EMAIL_DELIVERY="console",
            EMAIL_CONFIGURED=False,
            EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend",
        ):
            self.assertFalse(
                send_email("welcome", "person@example.com", subject="x", context={"display_name": "A"})
            )
        self.assertEqual(len(mail.outbox), 0)

    def test_report_template_renders_internal_notification(self):
        self.assertTrue(
            send_email(
                "report",
                "abuse@linkvora.test",
                subject="Abuse report",
                context={
                    "alias": "promo",
                    "short_url": "https://linkvora.test/promo/",
                    "destination": "https://example.com/x",
                    "reason_label": "Phishing",
                    "reported_at": "now",
                    "reporter_email": "",
                    "report_message": "Looks like phishing.",
                    "admin_url": "https://linkvora.test/admin-panel/reports/",
                },
            )
        )
        self.assertIn("phishing", mail.outbox[0].body.lower())


class BrevoTransportTests(TestCase):
    @override_settings(
        EMAIL_DELIVERY="brevo",
        EMAIL_CONFIGURED=True,
        BREVO_API_KEY="test-key",
        DEFAULT_FROM_EMAIL="Linkvora <no-reply@linkvora.test>",
        SITE_URL="https://linkvora.test",
        CANONICAL_URL="https://linkvora.test",
    )
    def test_api_error_is_captured_without_raising(self):
        from apps.core import mailer

        error = urllib.error.HTTPError(
            mailer.BREVO_ENDPOINT, 401, "Unauthorized", {}, None
        )
        with self.assertNoLogs("linkvora.email", level="CRITICAL"):
            with mock.patch("urllib.request.urlopen", side_effect=error):
                sent = send_email(
                    "welcome",
                    "person@example.com",
                    subject="Welcome",
                    context={"display_name": "Ada", "username": "ada", "links_url": "https://linkvora.test/"},
                    max_attempts=1,
                )
        self.assertFalse(sent)

    @override_settings(
        EMAIL_DELIVERY="brevo",
        EMAIL_CONFIGURED=True,
        BREVO_API_KEY="test-key",
        DEFAULT_FROM_EMAIL="Linkvora <no-reply@linkvora.test>",
        SITE_URL="https://linkvora.test",
        CANONICAL_URL="https://linkvora.test",
    )
    def test_api_request_uses_server_side_key_and_html(self):
        from unittest import mock

        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b"{}"
        with mock.patch("urllib.request.urlopen", return_value=response) as opener:
            sent = send_email(
                "welcome",
                "person@example.com",
                subject="Welcome",
                context={"display_name": "Ada", "username": "ada", "links_url": "https://linkvora.test/"},
            )
        self.assertTrue(sent)
        request = opener.call_args[0][0]
        self.assertEqual(request.get_header("Api-key"), "test-key")
        self.assertIn(b"htmlContent", request.data)


@override_settings(**EMAIL_TEST_SETTINGS)
class LoginAlertTests(TestCase):
    def test_sign_in_from_new_ip_emails_the_owner(self):
        user = User.objects.create_user(
            username="ada", email="ada@example.com", password="LinkvoraDemo!23", email_verified=True
        )
        User.objects.filter(pk=user.pk).update(last_login_ip="10.0.0.1")
        mail.outbox = []

        self.client.post(
            reverse("accounts:login"),
            {"identifier": "ada", "password": "LinkvoraDemo!23"},
            REMOTE_ADDR="10.0.0.2",
        )

        self.assertTrue(any("New sign-in" in m.subject for m in mail.outbox))
        user.refresh_from_db()
        self.assertEqual(user.last_login_ip, "10.0.0.2")


class HealthCheckTests(TestCase):
    def test_health_reports_database_and_cache(self):
        response = self.client.get("/healthz/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["database"], "ok")
        self.assertEqual(payload["cache"], "ok")
        self.assertIn("email", payload)

    @override_settings(HEALTH_CHECK_TOKEN="probe-token")
    def test_detail_block_requires_matching_token(self):
        self.assertNotIn("detail", self.client.get("/healthz/").json())
        with_token = self.client.get("/healthz/", {"token": "probe-token"}).json()
        self.assertIn("detail", with_token)
        self.assertIn("email_delivery", with_token["detail"])


@override_settings(**EMAIL_TEST_SETTINGS)
class WorkflowEmailTests(TestCase):
    def setUp(self):
        mail.outbox = []

    def test_registration_sends_otp_then_welcome_after_verification(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "full_name": "Ada Lovelace",
                "username": "ada_new",
                "email": "ada_new@example.com",
                "password1": "LinkvoraDemo!23",
                "password2": "LinkvoraDemo!23",
                "terms": "on",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        user = User.objects.get(username="ada_new")
        self.assertFalse(user.email_verified)
        kinds = [message.subject for message in mail.outbox]
        self.assertIn("Verify your Linkvora email", kinds)
        self.assertNotIn("Welcome to Linkvora", kinds)

        otp_mail = next(m for m in mail.outbox if m.subject == "Verify your Linkvora email")
        code = re.search(r"\b(\d{6})\b", otp_mail.body).group(1)
        self.client.post(
            reverse("accounts:verify_otp"),
            {f"digit{i}": digit for i, digit in enumerate(code, start=1)},
        )
        self.assertTrue(User.objects.get(username="ada_new").email_verified)
        self.assertIn("Welcome to Linkvora", [m.subject for m in mail.outbox])

    def test_password_change_sends_confirmation(self):
        user = User.objects.create_user(
            username="ada", email="ada@example.com", password="LinkvoraDemo!23", email_verified=True
        )
        self.client.force_login(user)
        self.client.post(
            reverse("accounts:change_password"),
            {
                "old_password": "LinkvoraDemo!23",
                "new_password1": "LinkvoraNew!23",
                "new_password2": "LinkvoraNew!23",
            },
        )
        self.assertTrue(any("password was changed" in m.subject for m in mail.outbox))


@override_settings(
    EMAIL_DELIVERY="brevo",
    EMAIL_CONFIGURED=True,
    BREVO_API_KEY="test-key",
    DEFAULT_FROM_EMAIL="Linkvora <sender@linkvora.test>",
    EMAIL_SENDER_NAME="Linkvora",
    EMAIL_SENDER_ADDRESS="sender@linkvora.test",
    SUPPORT_EMAIL="help@linkvora.test",
    SITE_URL="https://linkvora.test",
    CANONICAL_URL="https://linkvora.test",
    EMAIL_REPLY_TO="help@linkvora.test",
)
class BrevoTransportBehaviourTests(TestCase):
    """Mocked Brevo responses: payload contract, retries, outage resilience."""

    @staticmethod
    def _accepted(message_id="<abc@smtp-relay>"):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = ('{"messageId": "%s"}' % message_id).encode()
        return response

    @staticmethod
    def _error(status):
        return urllib.error.HTTPError(
            "https://api.brevo.com/v3/smtp/email", status, "err", {}, None
        )

    def test_payload_matches_brevo_transactional_contract(self):
        with mock.patch("urllib.request.urlopen", return_value=self._accepted()) as opener:
            self.assertTrue(
                send_email(
                    "verify",
                    "person@example.com",
                    subject="Verify",
                    context={"display_name": "Ada", "email": "person@example.com", "verify_url": "https://x/y"},
                    reply_to="help@linkvora.test",
                )
            )
        request = opener.call_args[0][0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.full_url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(request.get_header("Api-key"), "test-key")
        body = json.loads(request.data.decode())
        self.assertEqual(body["sender"], {"name": "Linkvora", "email": "sender@linkvora.test"})
        self.assertEqual(body["to"], [{"email": "person@example.com"}])
        self.assertEqual(body["replyTo"], {"email": "help@linkvora.test"})
        self.assertIn("<table", body["htmlContent"])
        self.assertIn("Confirm your email address", body["htmlContent"])
        self.assertTrue(body["textContent"].strip())

    def test_permanent_failure_is_not_retried(self):
        with mock.patch("urllib.request.urlopen", side_effect=self._error(400)) as opener:
            self.assertFalse(send_email("welcome", "person@example.com", subject="Hi"))
        self.assertEqual(opener.call_count, 1)

    def test_temporary_failure_is_retried_once_then_given_up(self):
        with mock.patch("urllib.request.urlopen", side_effect=self._error(503)) as opener:
            with mock.patch("apps.core.mailer.time.sleep"):
                self.assertFalse(send_email("welcome", "person@example.com", subject="Hi"))
        self.assertEqual(opener.call_count, 2)

    def test_temporary_failure_recovers_on_retry(self):
        with mock.patch(
            "urllib.request.urlopen", side_effect=[self._error(429), self._accepted()]
        ) as opener:
            with mock.patch("apps.core.mailer.time.sleep"):
                self.assertTrue(send_email("welcome", "person@example.com", subject="Hi"))
        self.assertEqual(opener.call_count, 2)

    def test_invalid_recipient_never_touches_the_network(self):
        with mock.patch("urllib.request.urlopen") as opener:
            self.assertFalse(send_email("welcome", "not-an-address", subject="Hi"))
        opener.assert_not_called()

    def test_lookup_error_is_reported_not_raised(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("dns")):
            with mock.patch("apps.core.mailer.time.sleep"):
                self.assertFalse(send_email("welcome", "person@example.com", subject="Hi"))

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_CONFIGURED=True,
    )
    def test_registration_survives_a_brevo_outage(self):
        mail.outbox = []
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
            with mock.patch("apps.core.mailer.time.sleep"):
                response = self.client.post(
                    reverse("accounts:register"),
                    {
                        "full_name": "Ada Lovelace",
                        "username": "ada_outage",
                        "email": "ada_outage@example.com",
                        "password1": "LinkvoraDemo!23",
                        "password2": "LinkvoraDemo!23",
                        "terms": "on",
                    },
                )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username="ada_outage").exists())


@override_settings(**EMAIL_TEST_SETTINGS)
class LoginAlertDeduplicationTests(TestCase):
    def test_same_device_sign_in_does_not_repeat_the_alert(self):
        user = User.objects.create_user(
            username="bea", email="bea@example.com", password="LinkvoraDemo!23", email_verified=True
        )
        mail.outbox = []
        credentials = {"identifier": "bea", "password": "LinkvoraDemo!23"}

        self.client.post(reverse("accounts:login"), credentials, REMOTE_ADDR="10.0.0.9")
        self.client.post(reverse("accounts:logout"))
        mail.outbox = []
        self.client.post(reverse("accounts:login"), credentials, REMOTE_ADDR="10.0.0.9")

        self.assertFalse(any("New sign-in" in m.subject for m in mail.outbox))


@override_settings(**EMAIL_TEST_SETTINGS)
class PreferenceEmailTests(TestCase):
    def setUp(self):
        mail.outbox = []
        self.user = User.objects.create_user(
            username="prefs", email="prefs@example.com", password="LinkvoraDemo!23", email_verified=True
        )
        self.client.force_login(self.user)
        self.payload = {
            "theme_preference": "dark",
            "inapp_enabled": "on",
            "email_notifications": "on",
        }

    def test_toggling_email_notifications_sends_one_confirmation(self):
        self.client.post(reverse("accounts:preferences"), self.payload)
        subjects = [message.subject for message in mail.outbox]
        self.assertEqual(subjects.count("Email notifications are now on"), 1)
        self.assertIn("prefs@example.com", mail.outbox[0].to)

    def test_saving_an_unchanged_preference_sends_nothing(self):
        self.client.post(reverse("accounts:preferences"), self.payload)
        mail.outbox = []
        self.client.post(reverse("accounts:preferences"), self.payload)
        self.assertEqual(mail.outbox, [])


class ProductionDatabaseGuardTests(SimpleTestCase):
    """Vercel must never boot on an ephemeral SQLite database."""

    def _boot(self, **overrides):
        env = {
            **os.environ,
            "VERCEL": "1",
            "DEBUG": "False",
            "SECRET_KEY": "x" * 60,
        }
        env.update(overrides)
        return subprocess.run(
            [sys.executable, "-c", "import config.settings"],
            cwd=str(django_settings.BASE_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )

    def test_local_database_flag_is_refused_on_vercel(self):
        result = self._boot(USE_LOCAL_DB="True")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Refusing to start", result.stderr)

    def test_missing_database_url_is_refused_on_vercel(self):
        result = self._boot(USE_LOCAL_DB="False", DATABASE_URL="")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Refusing to start", result.stderr)

    def test_configuration_loads_with_a_pooler_url(self):
        result = self._boot(
            USE_LOCAL_DB="False",
            DATABASE_URL="postgresql://postgres.ref:secret@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_vercel_forces_https_redirect(self):
        result = self._boot(
            USE_LOCAL_DB="False",
            DATABASE_URL="postgresql://postgres.ref:secret@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres",
            SECURE_SSL_REDIRECT="False",
            ALLOWED_HOSTS="linkvora.example.com",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        check = subprocess.run(
            [
                sys.executable,
                "-c",
                "import config.settings as s; print(s.SECURE_SSL_REDIRECT, s.SESSION_COOKIE_SECURE, s.SECURE_PROXY_SSL_HEADER)",
            ],
            cwd=str(django_settings.BASE_DIR),
            env={
                **os.environ,
                "VERCEL": "1",
                "DEBUG": "False",
                "SECRET_KEY": "x" * 60,
                "USE_LOCAL_DB": "False",
                "DATABASE_URL": "postgresql://postgres.ref:secret@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres",
                "SECURE_SSL_REDIRECT": "False",
            },
            capture_output=True,
            text=True,
            timeout=90,
        )
        self.assertIn("True True", check.stdout)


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
