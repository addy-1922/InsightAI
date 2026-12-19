from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import User


@override_settings(JWT_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False, SECURE_SSL_REDIRECT=False)
class AuthenticationAPITests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.username = "insight-user"
        self.password = "SafePass!12345"
        self.user = User.objects.create_user(
            username=self.username,
            email="insight@example.com",
            password=self.password,
        )

    def test_register_and_login_uses_httponly_cookies(self):
        response = self.client.post("/api/auth/register/", {
            "username": "new-user",
            "email": "new@example.com",
            "password": self.password,
            "password_confirm": self.password,
            "role": "ADMIN",
            "is_staff": True,
        }, format="json")
        self.assertEqual(response.status_code, 201)
        created = User.objects.get(username="new-user")
        self.assertEqual(created.role, User.Role.USER)
        self.assertFalse(created.is_staff)

        login = self.client.post("/api/auth/login/", {
            "username": self.username,
            "password": self.password,
        }, format="json")
        self.assertEqual(login.status_code, 200)
        self.assertNotIn("access", login.data)
        self.assertNotIn("refresh", login.data)
        self.assertTrue(login.cookies["insight_access"]["httponly"])
        self.assertTrue(login.cookies["insight_refresh"]["httponly"])
        self.assertEqual(login.cookies["insight_access"]["path"], "/api/")
        self.assertEqual(login.cookies["insight_refresh"]["path"], "/api/auth/token/")

        current_user = self.client.get("/api/auth/me/")
        self.assertEqual(current_user.status_code, 200)
        self.assertEqual(current_user.data["username"], self.username)

    def test_login_recovers_when_expired_access_cookie_is_present(self):
        self.client.cookies["insight_access"] = "expired.invalid.token"
        response = self.client.post("/api/auth/login/", {
            "username": self.username, "password": self.password
        }, format="json")
        self.assertEqual(response.status_code, 200)

    def test_login_requires_csrf_token(self):
        client = APIClient(enforce_csrf_checks=True)
        denied = client.post("/api/auth/login/", {
            "username": self.username, "password": self.password
        }, format="json")
        self.assertEqual(denied.status_code, 403)

        client.get("/")
        csrf_token = client.cookies["csrftoken"].value
        accepted = client.post(
            "/api/auth/login/",
            {"username": self.username, "password": self.password},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(accepted.status_code, 200)

    def test_login_is_rate_limited(self):
        for _ in range(5):
            response = self.client.post("/api/auth/login/", {
                "username": self.username, "password": "incorrect"
            }, format="json")
            self.assertEqual(response.status_code, 401)
        limited = self.client.post("/api/auth/login/", {
            "username": self.username, "password": "incorrect"
        }, format="json")
        self.assertEqual(limited.status_code, 429)

    def test_refresh_rotates_and_rejects_reuse(self):
        login = self.client.post("/api/auth/login/", {
            "username": self.username, "password": self.password
        }, format="json")
        self.assertEqual(login.status_code, 200)
        old_refresh = self.client.cookies["insight_refresh"].value

        refreshed = self.client.post("/api/auth/token/refresh/", {}, format="json")
        self.assertEqual(refreshed.status_code, 200)
        new_refresh = self.client.cookies["insight_refresh"].value
        self.assertNotEqual(old_refresh, new_refresh)

        self.client.cookies["insight_refresh"] = old_refresh
        replay = self.client.post("/api/auth/token/refresh/", {}, format="json")
        self.assertEqual(replay.status_code, 401)

    def test_logout_clears_auth_cookies(self):
        self.client.post("/api/auth/login/", {
            "username": self.username, "password": self.password
        }, format="json")
        response = self.client.post("/api/auth/token/logout/", {}, format="json")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.cookies["insight_access"].value, "")
        self.assertEqual(response.cookies["insight_refresh"].value, "")
