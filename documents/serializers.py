import io
import os
import zipfile

import pymupdf
from docx import Document as DocxDocument
from rest_framework import serializers

from .models import Document


class DocumentSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True)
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

    def validate_file(self, uploaded_file):
        extension = os.path.splitext(uploaded_file.name)[1].lower()
        if extension not in {".pdf", ".docx", ".txt"}:
            raise serializers.ValidationError("Only PDF, DOCX and TXT files are allowed.")
        if uploaded_file.size <= 0:
            raise serializers.ValidationError("Empty files are not allowed.")
        if uploaded_file.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("File size cannot exceed 10 MB.")

        content = uploaded_file.read()
        uploaded_file.seek(0)

        try:
            if extension == ".pdf":
                if b"%PDF-" not in content[:1024]:
                    raise ValueError("Invalid PDF signature.")
                with pymupdf.open(stream=content, filetype="pdf") as pdf:
                    if pdf.is_encrypted or len(pdf) == 0 or len(pdf) > 500:
                        raise ValueError("PDF is encrypted, empty, or exceeds the 500-page limit.")
            elif extension == ".docx":
                with zipfile.ZipFile(io.BytesIO(content)) as archive:
                    entries = archive.infolist()
                    if len(entries) > 1000:
                        raise ValueError("DOCX contains too many embedded files.")
                    if "[Content_Types].xml" not in archive.namelist() or "word/document.xml" not in archive.namelist():
                        raise ValueError("Invalid DOCX document structure.")
                    total_uncompressed = sum(entry.file_size for entry in entries)
                    if total_uncompressed > 50 * 1024 * 1024:
                        raise ValueError("DOCX expands beyond the permitted size.")
                    for entry in entries:
                        if entry.compress_size and entry.file_size / entry.compress_size > 100:
                            raise ValueError("DOCX contains an unsafe compressed entry.")
                DocxDocument(io.BytesIO(content))
            else:
                if b"\x00" in content:
                    raise ValueError("Text files must not contain binary data.")
                content.decode("utf-8-sig")
        except Exception as error:
            raise serializers.ValidationError("The uploaded file is invalid or does not match its file type.") from error

        return uploaded_file

    def create(self, validated_data):
        uploaded_file = validated_data["file"]
        validated_data["file_type"] = os.path.splitext(uploaded_file.name)[1][1:].lower()
        validated_data["file_size"] = uploaded_file.size
        return super().create(validated_data)


class SemanticSearchSerializer(serializers.Serializer):
    query = serializers.CharField(required=True, allow_blank=False, max_length=1000)
    top_k = serializers.IntegerField(required=False, default=3, min_value=1, max_value=10)
