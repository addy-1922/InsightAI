from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from documents.models import Document, DocumentChunk
from rag.models import ChatMessage, Conversation
from .services import classify_document, compare_documents, extract_keywords, extract_topics


class DocumentCompareSerializer(serializers.Serializer):
    document_a = serializers.IntegerField(min_value=1)
    document_b = serializers.IntegerField(min_value=1)


class DocumentAnalysisView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        document = get_object_or_404(Document, pk=document_id, user=request.user)
        if not document.extracted_text:
            return Response(
                {"error": "Process the document before analysis."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({
            "document_id": document.id,
            "title": document.title,
            "classification": classify_document(document.extracted_text),
            "keywords": extract_keywords(document.extracted_text),
            "topics": extract_topics(document.extracted_text),
            "characters": len(document.extracted_text),
            "word_count": len(document.extracted_text.split()),
        })


class DocumentComparisonView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = DocumentCompareSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        first_id = serializer.validated_data["document_a"]
        second_id = serializer.validated_data["document_b"]

        if first_id == second_id:
            return Response(
                {"error": "Choose two different documents."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        first = get_object_or_404(Document, pk=first_id, user=request.user)
        second = get_object_or_404(Document, pk=second_id, user=request.user)

        try:
            result = compare_documents(first, second)
        except ValueError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)

        return Response({
            "document_a": {"id": first.id, "title": first.title},
            "document_b": {"id": second.id, "title": second.title},
            **result,
        })


class DashboardStatsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        docs = Document.objects.filter(user=request.user)
        total_documents = docs.count()
        processed_documents = docs.filter(processing_status=Document.ProcessingStatus.COMPLETED).count()
        failed_documents = docs.filter(processing_status=Document.ProcessingStatus.FAILED).count()
        total_chunks = DocumentChunk.objects.filter(document__user=request.user).count()
        total_questions = ChatMessage.objects.filter(
            conversation__user=request.user,
            role=ChatMessage.Role.USER,
        ).count()
        recent_conversations = [
            {
                "id": conv.id,
                "document_id": conv.document_id,
                "document_title": conv.document.title,
                "title": conv.title,
                "updated_at": conv.updated_at.isoformat(),
            }
            for conv in Conversation.objects.filter(user=request.user)
            .select_related("document")
            .order_by("-updated_at")[:5]
        ]
        return Response({
            "total_documents": total_documents,
            "processed_documents": processed_documents,
            "failed_documents": failed_documents,
            "total_chunks": total_chunks,
            "total_questions_asked": total_questions,
            "recent_conversations": recent_conversations,
        })
