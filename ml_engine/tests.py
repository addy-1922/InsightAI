from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from accounts.models import User
from documents.models import Document
from rag.models import ChatMessage, Conversation
from .services import classify_document, extract_keywords, extract_topics


class DocumentMLTests(SimpleTestCase):
    def test_keyword_extraction_returns_terms(self):
        result = extract_keywords(
            "Python Django backend development and machine learning research. "
            "Python Django applications use REST APIs and machine learning."
        )
        self.assertTrue(result)
        self.assertIn("keyword", result[0])

    def test_classifier_returns_a_label(self):
        result = classify_document(
            "Abstract methodology literature review experiment results "
            "academic research paper and scientific findings."
        )
        self.assertEqual(result["label"], "research_paper")
        self.assertIn("confidence", result)

    def test_extract_topics_returns_groups(self):
        text = (
            "Neural networks improve semantic search accuracy across academic documents. "
            "Vector embeddings encode paragraphs into dense numeric representations. "
            "PostgreSQL stores metadata and supports reliable production persistence. "
            "Docker containers simplify deployment across cloud environments."
        )
        topics = extract_topics(text, topic_count=2)
        self.assertTrue(len(topics) >= 1)
        self.assertIn("keywords", topics[0])


class MLAPITests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="ml-user", email="ml@example.com", password="SafePass!12345"
        )
        self.doc_a = Document.objects.create(
            user=self.user,
            title="Doc A",
            file_type="txt",
            file_size=120,
            extracted_text="Abstract methodology experiment results research paper academic study.",
            processing_status=Document.ProcessingStatus.COMPLETED,
        )
        self.doc_b = Document.objects.create(
            user=self.user,
            title="Doc B",
            file_type="txt",
            file_size=120,
            extracted_text="Invoice subtotal tax payment vendor customer amount due receipt.",
            processing_status=Document.ProcessingStatus.COMPLETED,
        )
        conv = Conversation.objects.create(user=self.user, document=self.doc_a, title="Test chat")
        ChatMessage.objects.create(conversation=conv, role=ChatMessage.Role.USER, content="Hello?")

    def test_compare_validates_integer_ids_and_same_doc(self):
        client = APIClient()
        client.force_authenticate(self.user)
        bad_id = client.post(
            "/api/ml/documents/compare/",
            {"document_a": "abc", "document_b": self.doc_b.id},
            format="json",
        )
        self.assertEqual(bad_id.status_code, 400)

        same_doc = client.post(
            "/api/ml/documents/compare/",
            {"document_a": self.doc_a.id, "document_b": self.doc_a.id},
            format="json",
        )
        self.assertEqual(same_doc.status_code, 400)

        ok = client.post(
            "/api/ml/documents/compare/",
            {"document_a": self.doc_a.id, "document_b": self.doc_b.id},
            format="json",
        )
        self.assertEqual(ok.status_code, 200)
        self.assertIn("similarity_percent", ok.data)

    def test_dashboard_stats_endpoint(self):
        client = APIClient()
        client.force_authenticate(self.user)
        response = client.get("/api/ml/dashboard/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_documents"], 2)
        self.assertEqual(response.data["processed_documents"], 2)
        self.assertEqual(response.data["total_questions_asked"], 1)
        self.assertEqual(len(response.data["recent_conversations"]), 1)
