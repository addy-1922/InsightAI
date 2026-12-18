from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from documents.models import Document
from .services import classify_document, extract_keywords, extract_topics, compare_documents


class DocumentAnalysisView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        document = get_object_or_404(Document, pk=document_id, user=request.user)
        if not document.extracted_text:
            return Response({"error": "Process the document before analysis."}, status=400)
        return Response({
            "document_id": document.id,
            "title": document.title,
            "classification": classify_document(document.extracted_text),
            "keywords": extract_keywords(document.extracted_text),
            "topics": extract_topics(document.extracted_text),
            "characters": len(document.extracted_text),
            "word_count": len(document.extracted_text.split())
        })


class DocumentComparisonView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        first_id = request.data.get("document_a")
        second_id = request.data.get("document_b")
        if not first_id or not second_id:
            return Response({"error": "document_a and document_b are required."}, status=400)
        first = get_object_or_404(Document, pk=first_id, user=request.user)
        second = get_object_or_404(Document, pk=second_id, user=request.user)
        if first.id == second.id:
            return Response({"error": "Choose two different documents."}, status=400)
        try:
            result = compare_documents(first, second)
        except ValueError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            "document_a": {"id": first.id, "title": first.title},
            "document_b": {"id": second.id, "title": second.title},
            **result
        })
