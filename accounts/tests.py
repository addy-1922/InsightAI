from django.test import TestCase
from rest_framework.test import APIClient

from .models import User


class AuthenticationAPITests(TestCase):
    def test_register_login_refresh_profile_and_logout(self):
        client = APIClient()
        payload = {
            "username": "insight-user",
            "email": "Insight@Example.COM",
            "password": "SafePass!12345",
            "password_confirm": "SafePass!12345",
        }
        response = client.post("/api/auth/register/", payload, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["email"], "insight@example.com")

        # Duplicate case-insensitive username/email must be rejected
        dup = client.post("/api/auth/register/", {
            **payload,
            "username": "INSIGHT-USER",
        }, format="json")
        self.assertEqual(dup.status_code, 400)

        login = client.post("/api/auth/login/", {
            "username": payload["username"],
            "password": payload["password"],
        }, format="json")
        self.assertEqual(login.status_code, 200)
        self.assertIn("access", login.data)
        self.assertIn("refresh", login.data)

        client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")

        profile = client.get("/api/auth/me/")
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.data["username"], "insight-user")
        self.assertEqual(profile.data["role"], User.Role.USER)

        updated = client.patch("/api/auth/me/", {"email": "updated@example.com"}, format="json")
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["email"], "updated@example.com")

        refreshed = client.post(
            "/api/auth/token/refresh/",
            {"refresh": login.data["refresh"]},
            format="json",
        )
        self.assertEqual(refreshed.status_code, 200)
        self.assertIn("access", refreshed.data)

        # Logout must blacklist the active refresh token
        active_refresh = refreshed.data.get("refresh", login.data["refresh"])
        logout = client.post("/api/auth/logout/", {"refresh": active_refresh}, format="json")
        self.assertEqual(logout.status_code, 200)

        reuse = client.post("/api/auth/token/refresh/", {"refresh": active_refresh}, format="json")
        self.assertEqual(reuse.status_code, 401)
