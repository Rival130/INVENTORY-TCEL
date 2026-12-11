from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class AuthenticationAndSessionSecurityTests(TestCase):
    def setUp(self):
        self.username = "staffuser"
        self.password = "StrongPass123!"
        self.user = User.objects.create_user(
            username=self.username,
            password=self.password,
        )

    def _login(self):
        return self.client.post(
            reverse("login"),
            {"username": self.username, "password": self.password},
        )

    def test_private_pages_redirect_unauthenticated_users_to_login(self):
        private_urls = [
            reverse("index"),
            reverse("products:list"),
            reverse("categories:category_list"),
            reverse("warehouse:warehouse_list"),
            reverse("stock:stock_list"),
            reverse("suppliers:supplier_list"),
            reverse("purchases:purchase_list"),
            reverse("reports:index"),
            reverse("requisitions:requisition_list"),
        ]
        login_url = reverse("login")
        for url in private_urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, f"Expected redirect for {url}")
            self.assertTrue(
                response["Location"].startswith(login_url),
                f"Expected {url} to redirect to {login_url}, got {response['Location']}",
            )

    def test_login_and_dashboard_access_with_no_cache_headers(self):
        response = self._login()
        self.assertRedirects(response, reverse("index"))

        dashboard = self.client.get(reverse("index"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, 'action="/logout/"')
        self.assertContains(dashboard, 'window.addEventListener("pageshow"')

        cache_control = dashboard.headers.get("Cache-Control", "")
        for directive in ("no-store", "no-cache", "must-revalidate", "max-age=0"):
            self.assertIn(directive, cache_control)
        self.assertEqual(dashboard.headers.get("Pragma"), "no-cache")
        self.assertEqual(dashboard.headers.get("Expires"), "0")

        status = self.client.get(reverse("session_status"))
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.json(), {"authenticated": True})

    def test_logout_invalidates_session_and_blocks_private_pages(self):
        self._login()
        old_session_key = self.client.session.session_key
        self.assertIsNotNone(old_session_key)
        self.assertTrue(Session.objects.filter(session_key=old_session_key).exists())

        logout_response = self.client.post(reverse("logout"))
        self.assertRedirects(logout_response, reverse("login"))
        self.assertIn("no-store", logout_response.headers.get("Cache-Control", ""))

        # Old session must be completely removed from the database
        self.assertFalse(Session.objects.filter(session_key=old_session_key).exists())

        # Session status must report unauthenticated
        status = self.client.get(reverse("session_status"))
        self.assertEqual(status.json(), {"authenticated": False})

        # Accessing dashboard after logout must redirect to login
        dashboard_after = self.client.get(reverse("index"))
        self.assertEqual(dashboard_after.status_code, 302)
        self.assertTrue(dashboard_after["Location"].startswith(reverse("login")))

        # Replaying the old session cookie must still be rejected
        self.client.cookies[settings.SESSION_COOKIE_NAME] = old_session_key
        replay_response = self.client.get(reverse("index"))
        self.assertEqual(replay_response.status_code, 302)
        self.assertTrue(replay_response["Location"].startswith(reverse("login")))

    def test_get_logout_does_not_terminate_authenticated_session(self):
        self._login()
        response = self.client.get(reverse("logout"))
        self.assertRedirects(response, reverse("index"))

        status = self.client.get(reverse("session_status"))
        self.assertEqual(status.json(), {"authenticated": True})

    def test_login_respects_safe_next_url_and_blocks_external_redirect(self):
        safe_next = reverse("products:list")
        response = self.client.post(
            f"{reverse('login')}?next={safe_next}",
            {"username": self.username, "password": self.password},
        )
        self.assertRedirects(response, safe_next)

        self.client.post(reverse("logout"))

        unsafe_response = self.client.post(
            f"{reverse('login')}?next=https://evil.example.com/phish",
            {"username": self.username, "password": self.password},
        )
        self.assertRedirects(unsafe_response, reverse("index"))
