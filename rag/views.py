from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from documents.models import Document
from documents.embedding_service import search_similar_chunks
from .models import Conversation, ChatMessage
from .serializers import AskQuestionSerializer, ConversationSerializer
from .services import generate_answer


class AskDocumentQuestionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, document_id):
        document = get_object_or_404(Document, pk=document_id, user=request.user)
        serializer = AskQuestionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        question = serializer.validated_data["question"].strip()
        top_k = serializer.validated_data["top_k"]

        try:
            sources = search_similar_chunks(document, question, top_k=top_k)
        except ValueError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)

        if not sources:
            return Response({"error": "No relevant document context found."}, status=404)

        conversation_id = serializer.validated_data.get("conversation_id")
        if conversation_id:
            conversation = get_object_or_404(
                Conversation, pk=conversation_id, user=request.user, document=document
            )
        else:
            conversation = Conversation.objects.create(
                user=request.user, document=document,
                title=question[:70] or "Document Q&A"
            )

        try:
            previous_messages = list(conversation.messages.order_by("-created_at")[:8])
            previous_messages.reverse()
            answer = generate_answer(question, sources, history=previous_messages)
        except RuntimeError as error:
            return Response({
                "error": str(error),
                "conversation_id": conversation.id,
                "retrieved_sources": sources
            }, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        ChatMessage.objects.create(
            conversation=conversation, role=ChatMessage.Role.USER, content=question
        )
        ChatMessage.objects.create(
            conversation=conversation, role=ChatMessage.Role.ASSISTANT,
            content=answer,
            sources=[{
                "chunk_id": item["chunk_id"],
                "chunk_index": item["chunk_index"],
                "page_number": item["page_number"],
                "similarity_score": item["similarity_score"],
                "excerpt": item["content"][:500]
            } for item in sources]
        )
        conversation.updated_at = timezone.now()
        conversation.save(update_fields=["updated_at"])

        return Response({
            "conversation_id": conversation.id,
            "document_id": document.id,
            "question": question,
            "answer": answer,
            "sources": [{
                "source": index + 1,
                "chunk_id": item["chunk_id"],
                "chunk_index": item["chunk_index"],
                "page_number": item["page_number"],
                "similarity_score": item["similarity_score"],
                "excerpt": item["content"][:500]
            } for index, item in enumerate(sources)]
        })


class ConversationListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ConversationSerializer

    def get_queryset(self):
        queryset = Conversation.objects.filter(user=self.request.user).select_related("document").prefetch_related("messages")
        document_id = self.request.query_params.get("document_id")
        if document_id:
            queryset = queryset.filter(document_id=document_id)
        return queryset


class ConversationDetailView(generics.RetrieveDestroyAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ConversationSerializer

    def get_queryset(self):
        return Conversation.objects.filter(user=self.request.user).select_related("document").prefetch_related("messages")
