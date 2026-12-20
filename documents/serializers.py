import os

from rest_framework import serializers

from .models import Document

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
MAX_FILE_SIZE = 10 * 1024 * 1024


class DocumentSerializer(serializers.ModelSerializer):
    total_chunks = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id", "title", "file", "file_type", "file_size",
            "processing_status", "uploaded_at", "total_chunks",
        ]
        read_only_fields = [
            "id", "file_type", "file_size", "processing_status",
            "uploaded_at", "total_chunks",
        ]

    def get_total_chunks(self, obj):
        annotated = getattr(obj, "chunks_count", None)
        if annotated is not None:
            return annotated
        return obj.chunks.count()

    def validate_file(self, file):
        extension = os.path.splitext(file.name or "")[1].lower()
        if extension not in ALLOWED_EXTENSIONS:
            raise serializers.ValidationError("Only PDF, DOCX and TXT files are allowed.")
        if file.size > MAX_FILE_SIZE:
            raise serializers.ValidationError("File size cannot exceed 10 MB.")
        if file.size == 0:
            raise serializers.ValidationError("Empty files are not allowed.")

        # Verify file signature (magic bytes) so renamed invalid files are rejected at upload
        pos = file.tell() if hasattr(file, "tell") else 0
        head = file.read(16)
        if hasattr(file, "seek"):
            file.seek(pos)

        if extension == ".pdf" and not head.startswith(b"%PDF-"):
            raise serializers.ValidationError("File content is not a valid PDF document.")
        if extension == ".docx" and not (head.startswith(b"PK\x03\x04") or head.startswith(b"PK\x05\x06")):
            raise serializers.ValidationError("File content is not a valid DOCX archive.")
        if extension == ".txt" and b"\x00" in head:
            raise serializers.ValidationError("Binary content is not allowed in TXT files.")

        return file

    def create(self, validated_data):
        file = validated_data["file"]
        validated_data["file_type"] = os.path.splitext(file.name)[1].replace(".", "").lower()
        validated_data["file_size"] = file.size
        return super().create(validated_data)


class SemanticSearchSerializer(serializers.Serializer):
    query = serializers.CharField(required=True, allow_blank=False, max_length=1000)
    top_k = serializers.IntegerField(required=False, default=3, min_value=1, max_value=10)
