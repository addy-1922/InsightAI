import os
import uuid

from django.conf import settings
from django.db import models


def document_upload_path(instance, filename):
    base_name = os.path.basename(filename or "upload")
    extension = os.path.splitext(base_name)[1].lower()
    safe_stem = "".join(ch for ch in os.path.splitext(base_name)[0] if ch.isalnum() or ch in ("-", "_"))[:60] or "document"
    return f"documents/user_{instance.user.id}/{uuid.uuid4().hex[:12]}_{safe_stem}{extension}"


class Document(models.Model):

    class ProcessingStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PROCESSING = "PROCESSING", "Processing"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="documents"
    )
    extracted_text = models.TextField(blank=True, null=True)
    title = models.CharField(max_length=255)
    file = models.FileField(upload_to=document_upload_path)
    file_type = models.CharField(max_length=10)
    file_size = models.PositiveBigIntegerField()
    processing_status = models.CharField(
        max_length=20,
        choices=ProcessingStatus.choices,
        default=ProcessingStatus.PENDING
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title

    def delete(self, *args, **kwargs):
        file_name = self.file.name if self.file else ""
        storage = self.file.storage if self.file else None
        result = super().delete(*args, **kwargs)
        if file_name and storage is not None:
            import logging
            from django.db import transaction

            def _remove_file():
                try:
                    storage.delete(file_name)
                except Exception as exc:
                    logging.getLogger(__name__).warning(
                        "Failed to delete stored file %s: %s", file_name, exc
                    )

            transaction.on_commit(_remove_file)
        return result


class DocumentChunk(models.Model):
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name="chunks"
    )
    chunk_index = models.PositiveIntegerField()
    content = models.TextField()
    page_number = models.PositiveIntegerField(null=True, blank=True)
    embedding = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["chunk_index"]
        unique_together = ("document", "chunk_index")

    def __str__(self):
        return f"{self.document.title} - Chunk {self.chunk_index}"