import json
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from accounts.models import User
from documents.models import Document
from .models import ChatMessage, Conversation
from .services import check_llm_health, generate_answer


class OllamaServiceTests(SimpleTestCase):
    @patch.dict("os.environ", {
        "DJANGO_DEBUG": "False",
        "LLM_PROVIDER": "ollama",
        "OLLAMA_BASE_URL": "https://ollama.example.com",
        "OLLAMA_API_KEY": "secret-ollama-token",
    })
    @patch("rag.services.urlopen")
    def test_generate_answer_sends_context_and_bearer_auth(self, mock_urlopen):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"response": "The document describes semantic search. [Source 1]"}).encode()

        mock_urlopen.return_value = FakeResponse()
        answer = generate_answer(
            "What is described?",
            [{"chunk_index": 0, "page_number": 2, "content": "Semantic search retrieves relevant passages."}],
        )
        self.assertIn("[Source 1]", answer)
        sent_request = mock_urlopen.call_args.args[0]
        payload = json.loads(sent_request.data.decode())
        self.assertIn("Semantic search retrieves relevant passages.", payload["prompt"])
        self.assertEqual(sent_request.get_header("Authorization"), "Bearer secret-ollama-token")

    @patch.dict("os.environ", {
        "DJANGO_DEBUG": "False",
        "ALLOW_LOCAL_OLLAMA": "False",
        "LLM_PROVIDER": "ollama",
        "OLLAMA_BASE_URL": "http://localhost:11434",
    })
    def test_production_rejects_localhost_ollama(self):
        with self.assertRaises(RuntimeError):
            generate_answer("Question?", [{"chunk_index": 0, "page_number": 1, "content": "Text."}])

    @patch.dict("os.environ", {
        "DJANGO_DEBUG": "False",
        "LLM_PROVIDER": "ollama",
        "OLLAMA_BASE_URL": "ftp://invalid.host",
    })
    def test_invalid_ollama_url_raises_runtime_error(self):
        with self.assertRaises(RuntimeError):
            generate_answer("Question?", [{"chunk_index": 0, "page_number": 1, "content": "Text."}])

    @patch.dict("os.environ", {
        "DJANGO_DEBUG": "False",
        "LLM_PROVIDER": "ollama",
        "OLLAMA_BASE_URL": "https://ollama.example.com",
        "OLLAMA_MODEL": "llama3.2:3b",
    })
    @patch("rag.services.urlopen")
    def test_check_llm_health_reports_reachable_model(self, mock_urlopen):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"models": [{"name": "llama3.2:3b"}]}).encode()

        mock_urlopen.return_value = FakeResponse()
        status = check_llm_health()
        self.assertTrue(status["reachable"])
        self.assertTrue(status["model_available"])


class RAGAccessTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="rag-owner", email="rag-owner@example.com", password="SafePass!12345"
        )
        self.other = User.objects.create_user(
            username="rag-other", email="rag-other@example.com", password="SafePass!12345"
        )
        self.document = Document.objects.create(
            user=self.owner,
            title="Research notes",
            file_type="txt",
            file_size=100,
            extracted_text="A sufficiently long extracted document for RAG testing.",
            processing_status=Document.ProcessingStatus.COMPLETED,
        )

    @patch("rag.views.generate_answer", return_value="A grounded answer. [Source 1]")
    @patch("rag.views.search_similar_chunks")
    def test_question_creates_conversation_and_citations(self, mock_search, _mock_answer):
        mock_search.return_value = [{
            "chunk_id": 12,
            "chunk_index": 0,
            "content": "Evidence from the document.",
            "page_number": 1,
            "similarity_score": 0.81,
        }]
        client = APIClient()
        client.force_authenticate(self.owner)
        response = client.post(
            f"/api/rag/documents/{self.document.id}/ask/",
            {"question": "What is the evidence?"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["answer"], "A grounded answer. [Source 1]")
        self.assertEqual(len(response.data["sources"]), 1)
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(ChatMessage.objects.count(), 2)

    @patch("rag.views.generate_answer", side_effect=RuntimeError("Ollama unavailable"))
    @patch("rag.views.search_similar_chunks")
    def test_llm_failure_does_not_create_orphan_conversation(self, mock_search, _mock_answer):
        mock_search.return_value = [{
            "chunk_id": 12,
            "chunk_index": 0,
            "content": "Evidence from the document.",
            "page_number": 1,
            "similarity_score": 0.81,
        }]
        client = APIClient()
        client.force_authenticate(self.owner)
        response = client.post(
            f"/api/rag/documents/{self.document.id}/ask/",
            {"question": "What happens when Ollama is down?"},
            format="json",
        )
        self.assertEqual(response.status_code, 503)
        self.assertIsNone(response.data["conversation_id"])
        self.assertEqual(Conversation.objects.count(), 0)
        self.assertEqual(ChatMessage.objects.count(), 0)

    def test_invalid_document_id_filter_returns_empty_list(self):
        client = APIClient()
        client.force_authenticate(self.owner)
        response = client.get("/api/rag/conversations/?document_id=not-an-int")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_user_cannot_ask_questions_about_another_users_document(self):
        client = APIClient()
        client.force_authenticate(self.other)
        response = client.post(
            f"/api/rag/documents/{self.document.id}/ask/",
            {"question": "Tell me about it"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
