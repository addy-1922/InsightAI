from django.test import TestCase
from rest_framework.test import APIClient
from accounts.models import User
from .models import Document


class DocumentOwnershipTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="owner", email="owner@example.com", password="SafePass!12345"
        )
        self.other = User.objects.create_user(
            username="other", email="other@example.com", password="SafePass!12345"
        )
        self.document = Document.objects.create(
            user=self.user, title="Private notes", file_type="txt", file_size=4
        )

    def test_user_cannot_access_another_users_document(self):
        client = APIClient()
        client.force_authenticate(self.other)
        response = client.get(f"/api/documents/{self.document.id}/")
        self.assertEqual(response.status_code, 404)

    def test_document_list_is_user_scoped(self):
        client = APIClient()
        client.force_authenticate(self.other)
        response = client.get("/api/documents/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)
