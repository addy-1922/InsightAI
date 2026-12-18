from django.test import TestCase
from rest_framework.test import APIClient
from .models import User


class AuthenticationAPITests(TestCase):
    def test_register_and_login(self):
        client = APIClient()
        payload = {
            "username": "insight-user",
            "email": "insight@example.com",
            "password": "SafePass!12345",
            "password_confirm": "SafePass!12345",
        }
        response = client.post("/api/auth/register/", payload, format="json")
        self.assertEqual(response.status_code, 201)
        login = client.post("/api/auth/login/", {
            "username": payload["username"], "password": payload["password"]
        }, format="json")
        self.assertEqual(login.status_code, 200)
        self.assertIn("access", login.data)
