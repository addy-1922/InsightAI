import os
from rest_framework import serializers
from .models import Document


class DocumentSerializer(serializers.ModelSerializer):
    total_chunks = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id", "title", "file", "file_type", "file_size",
            "processing_status", "uploaded_at", "total_chunks"
        ]
        read_only_fields = [
            "id", "file_type", "file_size", "processing_status",
            "uploaded_at", "total_chunks"
        ]

    def get_total_chunks(self, obj):
        return obj.chunks.count()

    def validate_file(self, file):
        allowed_extensions = [".pdf", ".docx", ".txt"]
        extension = os.path.splitext(file.name)[1].lower()
        if extension not in allowed_extensions:
            raise serializers.ValidationError("Only PDF, DOCX and TXT files are allowed.")
        if file.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("File size cannot exceed 10 MB.")
        if file.size == 0:
            raise serializers.ValidationError("Empty files are not allowed.")
        return file

    def create(self, validated_data):
        file = validated_data["file"]
        validated_data["file_type"] = os.path.splitext(file.name)[1].replace(".", "").lower()
        validated_data["file_size"] = file.size
        return super().create(validated_data)


class SemanticSearchSerializer(serializers.Serializer):
    query = serializers.CharField(required=True, allow_blank=False, max_length=1000)
    top_k = serializers.IntegerField(required=False, default=3, min_value=1, max_value=10)
