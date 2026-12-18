from django.contrib import admin
from .models import Document, DocumentChunk

class DocumentChunkInline(admin.TabularInline):
    model = DocumentChunk
    extra = 0
    readonly_fields = ("chunk_index", "page_number", "content")

@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "file_type", "file_size", "processing_status", "uploaded_at")
    list_filter = ("file_type", "processing_status", "uploaded_at")
    search_fields = ("title", "user__email", "user__username")
    inlines = [DocumentChunkInline]
