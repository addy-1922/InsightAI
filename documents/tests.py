from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from .models import Document
from .serializers import DocumentSerializer
from django.test import override_settings

@override_settings(SECURE_SSL_REDIRECT=False)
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

    def test_user_cannot_delete_another_users_document(self):
        client = APIClient()
        client.force_authenticate(self.other)
        response = client.delete(f"/api/documents/{self.document.id}/")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Document.objects.filter(pk=self.document.pk).exists())

    def test_document_list_is_user_scoped(self):
        client = APIClient()
        client.force_authenticate(self.other)
        response = client.get("/api/documents/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_file_url_is_not_exposed_in_document_api(self):
        data = DocumentSerializer(instance=self.document).data
        self.assertNotIn("file", data)


class DocumentUploadValidationTests(TestCase):
    def test_rejects_html_disguised_as_pdf(self):
        upload = SimpleUploadedFile("payload.pdf", b"<html><script>alert(1)</script></html>")
        serializer = DocumentSerializer(data={"title": "Payload", "file": upload})
        self.assertFalse(serializer.is_valid())
        self.assertIn("file", serializer.errors)

    def test_accepts_utf8_text_file(self):
        upload = SimpleUploadedFile("notes.txt", "Research notes".encode("utf-8"))
        serializer = DocumentSerializer(data={"title": "Notes", "file": upload})
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_rejects_binary_content_disguised_as_text(self):
        upload = SimpleUploadedFile("payload.txt", b"hello\x00<script>")
        serializer = DocumentSerializer(data={"title": "Payload", "file": upload})
        self.assertFalse(serializer.is_valid())
