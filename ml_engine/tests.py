from django.test import SimpleTestCase
from .services import classify_document, extract_keywords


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
        self.assertIn("label", result)
        self.assertIn("confidence", result)
