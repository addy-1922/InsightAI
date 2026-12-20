from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from accounts.models import User
from .models import Document, DocumentChunk
from .services import chunk_document_pages, create_document_chunks, extract_txt


class DocumentServiceTests(SimpleTestCase):
    def test_extract_txt_strips_bom(self):
        self.assertEqual(extract_txt(b"\xef\xbb\xbfHello research"), "Hello research")

    def test_chunk_document_pages_preserves_page_numbers(self):
        text = "--- Page 1 ---\nAlpha content here.\n--- Page 2 ---\nBeta content here."
        chunks = chunk_document_pages(text, chunk_size=100, overlap=10)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0][1], 1)
        self.assertEqual(chunks[1][1], 2)


class DocumentOwnershipAndValidationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="owner", email="owner@example.com", password="SafePass!12345"
        )
        self.other = User.objects.create_user(
            username="other", email="other@example.com", password="SafePass!12345"
        )
        self.document = Document.objects.create(
            user=self.user,
            title="Private notes",
            file_type="txt",
            file_size=30,
            extracted_text="Private document content for chunk testing.",
            processing_status=Document.ProcessingStatus.COMPLETED,
        )

    def test_user_cannot_access_another_users_document(self):
        client = APIClient()
        client.force_authenticate(self.other)
        self.assertEqual(client.get(f"/api/documents/{self.document.id}/").status_code, 404)
        self.assertEqual(client.post(f"/api/documents/{self.document.id}/process/").status_code, 404)
        self.assertEqual(client.post(f"/api/documents/{self.document.id}/chunks/").status_code, 404)
        self.assertEqual(client.post(f"/api/documents/{self.document.id}/embeddings/").status_code, 404)
        self.assertEqual(client.delete(f"/api/documents/{self.document.id}/").status_code, 404)

    def test_document_list_is_user_scoped_and_filterable(self):
        client = APIClient()
        client.force_authenticate(self.other)
        response = client.get("/api/documents/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

        client.force_authenticate(self.user)
        found = client.get("/api/documents/?search=Private&status=COMPLETED")
        self.assertEqual(found.status_code, 200)
        self.assertEqual(len(found.data), 1)
        missed = client.get("/api/documents/?search=Nonexistent")
        self.assertEqual(len(missed.data), 0)

    def test_upload_rejects_spoofed_pdf_magic_bytes(self):
        client = APIClient()
        client.force_authenticate(self.user)
        fake_pdf = SimpleUploadedFile("fake.pdf", b"not actually a pdf", content_type="application/pdf")
        response = client.post("/api/documents/", {"title": "Spoofed", "file": fake_pdf}, format="multipart")
        self.assertEqual(response.status_code, 400)

    def test_upload_rejects_empty_and_invalid_extension(self):
        client = APIClient()
        client.force_authenticate(self.user)
        empty = SimpleUploadedFile("empty.txt", b"", content_type="text/plain")
        self.assertEqual(
            client.post("/api/documents/", {"title": "Empty", "file": empty}, format="multipart").status_code,
            400,
        )
        exe = SimpleUploadedFile("bad.exe", b"MZ123", content_type="application/octet-stream")
        self.assertEqual(
            client.post("/api/documents/", {"title": "Bad", "file": exe}, format="multipart").status_code,
            400,
        )

    def test_create_document_chunks_persists_rows(self):
        count = create_document_chunks(self.document)
        self.assertEqual(count, 1)
        self.assertEqual(DocumentChunk.objects.filter(document=self.document).count(), 1)
