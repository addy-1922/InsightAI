from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .embedding_service import generate_embeddings, get_embedding_dimensions, search_similar_chunks
from .models import Document
from .serializers import DocumentSerializer, SemanticSearchSerializer
from .services import create_document_chunks, extract_document_text


class DocumentListCreateView(generics.ListCreateAPIView):
    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        queryset = (
            Document.objects.filter(user=self.request.user)
            .annotate(chunks_count=Count("chunks"))
            .order_by("-uploaded_at")
        )
        search = self.request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(Q(title__icontains=search) | Q(file_type__icontains=search))
        status_filter = self.request.query_params.get("status", "").strip().upper()
        if status_filter in set(Document.ProcessingStatus.values):
            queryset = queryset.filter(processing_status=status_filter)
        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class DocumentDetailView(generics.RetrieveDestroyAPIView):
    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Document.objects.filter(user=self.request.user).annotate(chunks_count=Count("chunks"))


class DocumentProcessView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        document = get_object_or_404(Document, pk=pk, user=request.user)
        document.processing_status = Document.ProcessingStatus.PROCESSING
        document.save(update_fields=["processing_status"])

        try:
            extracted_text = extract_document_text(document)
            if not extracted_text.strip():
                raise ValueError("No readable text found in document.")

            document.extracted_text = extracted_text
            document.processing_status = Document.ProcessingStatus.COMPLETED
            document.save(update_fields=["extracted_text", "processing_status"])

            return Response({
                "message": "Document processed successfully.",
                "document_id": document.id,
                "processing_status": document.processing_status,
                "total_characters": len(extracted_text),
                "preview": extracted_text[:500],
            })
        except Exception as error:
            document.processing_status = Document.ProcessingStatus.FAILED
            document.save(update_fields=["processing_status"])
            return Response({
                "error": str(error),
                "processing_status": document.processing_status,
            }, status=status.HTTP_400_BAD_REQUEST)


class DocumentChunkView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        document = get_object_or_404(Document, pk=pk, user=request.user)
        if document.processing_status != Document.ProcessingStatus.COMPLETED:
            return Response(
                {"error": "Process the document before creating chunks."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            total_chunks = create_document_chunks(document)
            return Response({
                "message": "Document chunked successfully.",
                "document_id": document.id,
                "total_chunks": total_chunks,
            })
        except ValueError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)


class DocumentSearchView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        document = get_object_or_404(Document, pk=pk, user=request.user)
        serializer = SemanticSearchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        query = serializer.validated_data["query"]
        top_k = serializer.validated_data["top_k"]

        try:
            results = search_similar_chunks(document=document, query=query, top_k=top_k)
            return Response({
                "document_id": document.id,
                "document_title": document.title,
                "query": query,
                "total_results": len(results),
                "results": results,
            })
        except ValueError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)


class DocumentEmbeddingView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        document = get_object_or_404(Document, pk=pk, user=request.user)
        if document.processing_status != Document.ProcessingStatus.COMPLETED:
            return Response(
                {"error": "Process the document before generating embeddings."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            total = generate_embeddings(document)
            return Response({
                "message": "Embeddings generated successfully.",
                "document_id": document.id,
                "embedded_chunks": total,
                "dimensions": get_embedding_dimensions(document),
            })
        except ValueError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)
