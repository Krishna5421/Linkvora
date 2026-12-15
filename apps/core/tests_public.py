"""Public informational pages, contact form, report page and error pages."""

import re

from django.core import mail
from django.core.cache import cache
from django.template.loader import render_to_string
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.links.models import ShortLink

EMAIL_TEST_SETTINGS = dict(
    EMAIL_DELIVERY="django",
    BREVO_API_KEY="",
    EMAIL_CONFIGURED=True,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="Linkvora <no-reply@linkvora.test>",
    SUPPORT_EMAIL="support@linkvora.test",
    SITE_URL="https://linkvora.test",
    CANONICAL_URL="https://linkvora.test",
    EMAIL_REPLY_TO="support@linkvora.test",
)

PUBLIC_PAGES = [
    "/",
    "/tools/",
    "/about/",
    "/privacy/",
    "/terms/",
    "/contact/",
    "/report/",
]


class PublicPageTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox = []

    def test_public_pages_render_without_placeholder_warnings(self):
        for path in PUBLIC_PAGES:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                html = response.content.decode().lower()
                for phrase in (
                    "examples for this deployment",
                    "configure your own support addresses",
                    "lorem ipsum",
                    "todo:",
                ):
                    self.assertNotIn(phrase, html)

    def test_footer_and_navigation_links_are_complete(self):
        response = self.client.get("/about/")
        for href in (
            "/terms/",
            "/privacy/",
            "/contact/",
            "/report/",
            "/tools/",
            "/#features",
            "/#how",
            "/#faq",
            "/#security",
            "/healthz/",
        ):
            self.assertContains(response, f'href="{href}"')
        self.assertContains(response, 'aria-current="page"')
        self.assertContains(response, "Contact")

    def test_terms_have_all_sections_and_table_of_contents(self):
        response = self.client.get("/terms/")
        anchors = [
            "acceptance",
            "accounts",
            "acceptable-use",
            "prohibited",
            "links",
            "termination",
            "availability",
            "third-parties",
            "intellectual-property",
            "liability",
            "changes",
            "contact",
        ]
        for anchor in anchors:
            self.assertContains(response, f'id="{anchor}"')
            self.assertContains(response, f'href="#{anchor}"')
        self.assertContains(response, "Last updated: 15 December 2026")
        self.assertContains(response, "Back to top")

    def test_privacy_has_required_sections_and_accurate_terms(self):
        response = self.client.get("/privacy/")
        anchors = [
            "information-we-collect",
            "account-information",
            "link-data",
            "click-analytics",
            "cookies",
            "email",
            "storage-security",
            "retention",
            "rights-deletion",
            "third-parties",
            "updates",
            "contact",
        ]
        for anchor in anchors:
            self.assertContains(response, f'id="{anchor}"')
            self.assertContains(response, f'href="#{anchor}"')
        for text in (
            "linkvora_session",
            "csrftoken",
            "Brevo",
            "visitor pseudonym",
            "Delete your account",
            "Last updated: 15 December 2026",
        ):
            self.assertContains(response, text)

    def test_about_page_describes_real_features(self):
        response = self.client.get("/about/")
        self.assertContains(response, "What Linkvora is")
        self.assertContains(response, "Why it exists")
        self.assertContains(response, "What you can do")
        self.assertContains(response, "How it is built")
        for text in (
            "Create and customise",
            "Organise and find",
            "Measure and understand",
            "Publish and share",
            "Simplicity",
            "Reliability",
            "Privacy",
            "Performance",
            "No billing",
        ):
            self.assertContains(response, text)

    def test_landing_faq_and_security_copy_are_updated(self):
        response = self.client.get("/")
        self.assertContains(response, "Do I need to verify my email?")
        self.assertContains(response, "How do I change my email or delete my account?")
        self.assertContains(response, "Verified accounts, safer sessions")
        self.assertNotContains(response, "Ten building blocks")


@override_settings(**EMAIL_TEST_SETTINGS)
class ContactPageTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox = []

    def payload(self, **overrides):
        data = {
            "category": "support",
            "name": "Ada Lovelace",
            "email": "ada@example.com",
            "message": "My short link does not redirect any more. Can you help?",
            "website": "",
        }
        data.update(overrides)
        return data

    def test_page_lists_categories_and_uses_configured_support_email(self):
        response = self.client.get("/contact/")
        for text in (
            "General enquiries",
            "Technical support",
            "Report abuse",
            "Security vulnerability disclosure",
            "Feedback and suggestions",
        ):
            self.assertContains(response, text)
        self.assertContains(response, "support@linkvora.test")
        self.assertContains(response, "mailto:support@linkvora.test")
        self.assertContains(response, 'name="category"')
        self.assertContains(response, 'name="message"')
        self.assertContains(response, 'name="website"')
        self.assertNotContains(response, "hello@linkvora.app")
        self.assertNotContains(response, "security@linkvora.app")

    def test_category_query_preselects_topic(self):
        response = self.client.get(reverse("core:contact") + "?category=security")
        self.assertEqual(response.context["form"]["category"].value(), "security")

    def test_valid_message_sends_email_to_support(self):
        response = self.client.post(reverse("core:contact"), self.payload())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Message sent")
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["support@linkvora.test"])
        self.assertEqual(message.reply_to, ["ada@example.com"])
        self.assertIn("Technical support", message.subject)
        self.assertIn("My short link does not redirect", message.body)
        self.assertIn("Ada Lovelace", message.body)
        self.assertIn("ada@example.com", message.body)
        self.assertTrue(any("<table" in html for html, _mime in message.alternatives))

    def test_invalid_message_shows_errors_and_sends_nothing(self):
        response = self.client.post(
            reverse("core:contact"), self.payload(email="not-an-email", message="short")
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(response, "Enter a valid email address")
        self.assertContains(response, "at least 10 characters")
        self.assertNotContains(response, "Message sent")

    def test_honeypot_field_blocks_spam_silently(self):
        response = self.client.post(
            reverse("core:contact"), self.payload(website="https://spam.example")
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Message sent")
        self.assertEqual(len(mail.outbox), 0)

    def test_rate_limit_stops_repeated_messages(self):
        for _ in range(5):
            response = self.client.post(reverse("core:contact"), self.payload())
            self.assertEqual(response.status_code, 200)
        sixth = self.client.post(reverse("core:contact"), self.payload())
        self.assertContains(sixth, "Too many messages")
        self.assertEqual(len(mail.outbox), 5)

    def test_unconfigured_email_hides_form_gracefully(self):
        with override_settings(EMAIL_CONFIGURED=False):
            page = self.client.get(reverse("core:contact"))
            self.assertEqual(page.status_code, 200)
            self.assertContains(page, "temporarily unavailable")
            self.assertNotContains(page, 'name="message"')
            posted = self.client.post(reverse("core:contact"), self.payload())
        self.assertEqual(posted.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(posted, "temporarily unavailable")

    def test_empty_support_email_shows_no_placeholder_address(self):
        with override_settings(EMAIL_CONFIGURED=False, SUPPORT_EMAIL=""):
            page = self.client.get(reverse("core:contact"))
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, "mailto:")
        self.assertNotContains(page, "hello@linkvora.app")
        self.assertContains(page, "Please try again later")


class ReportPageTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_report_page_renders_form(self):
        response = self.client.get("/report/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="alias"')
        self.assertContains(response, 'name="reason"')
        self.assertContains(response, 'name="message"')
        self.assertContains(response, 'name="email"')

    def test_unknown_alias_shows_inline_error_with_form(self):
        response = self.client.post(
            reverse("core:report"), {"alias": "missing-alias", "reason": "phishing"}
        )
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "couldn", status_code=404)
        self.assertContains(response, 'name="reason"', status_code=404)
        self.assertContains(response, "missing-alias", status_code=404)

    def test_invalid_reason_keeps_reason_options(self):
        ShortLink.objects.create(alias="reported-test", original_url="https://example.com/x")
        response = self.client.post(
            reverse("core:report"), {"alias": "reported-test", "reason": "bogus"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "choose a reason", status_code=400)
        self.assertContains(response, "Phishing or credential theft", status_code=400)
        self.assertContains(response, "reported-test", status_code=400)


class ErrorPageTests(TestCase):
    def test_404_page_is_helpful_and_styled(self):
        response = self.client.get("/definitely/not/a/real/page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)
        self.assertContains(response, "Back to home", status_code=404)
        self.assertContains(response, "Contact support", status_code=404)
        self.assertContains(response, "public.", status_code=404)

    def test_all_error_templates_render(self):
        cases = (
            (400, "Bad request"),
            (403, "Access denied"),
            (405, "Method not allowed"),
            (429, "Slow down"),
            (500, "Something went wrong"),
        )
        for code, heading in cases:
            with self.subTest(code=code):
                html = render_to_string(
                    "errors/_page.html",
                    {
                        "status_code": code,
                        "heading": heading,
                        "description": "Test description.",
                    },
                )
                self.assertIn(heading, html)
                self.assertIn(str(code), html)
                self.assertIn("Back to home", html)
                self.assertIn("public.", html)


class PublicLinkCrawlTests(TestCase):
    def test_internal_links_on_public_pages_resolve(self):
        cache.clear()
        href_re = re.compile(r'href="(/[^"#]*)"')
        checked = {}
        for page in PUBLIC_PAGES + ["/this/page/is-missing/"]:
            response = self.client.get(page)
            html = response.content.decode()
            for href in href_re.findall(html):
                path = href.split("?")[0].split("#")[0]
                if not path or path.startswith("/static/") or path.startswith("/media/"):
                    continue
                if path not in checked:
                    checked[path] = self.client.get(path).status_code
        broken = {path: status for path, status in checked.items() if status not in (200, 302)}
        self.assertEqual(broken, {})
