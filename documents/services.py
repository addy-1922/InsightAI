import io
import re
from pathlib import Path

import pymupdf
from django.db import transaction
from docx import Document as DocxDocument

from .models import DocumentChunk


def extract_pdf(file_bytes):
    pages = []
    try:
        with pymupdf.open(stream=file_bytes, filetype="pdf") as pdf:
            if pdf.is_encrypted:
                raise ValueError("Password-protected PDF files are not supported.")
            for page_number, page in enumerate(pdf, start=1):
                page_text = page.get_text("text").strip()
                if page_text:
                    pages.append((page_number, page_text))
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Failed to read PDF file: {exc}") from exc

    return "\n".join(
        f"--- Page {number} ---\n{text}" for number, text in pages
    ).strip()


def extract_docx(file_bytes):
    try:
        document = DocxDocument(io.BytesIO(file_bytes))
    except Exception as exc:
        raise ValueError(f"Failed to read DOCX file: {exc}") from exc
    paragraphs = [p.text.strip() for p in document.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)


def extract_txt(file_bytes):
    try:
        return file_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return file_bytes.decode("utf-8", errors="replace")


def extract_document_text(document):
    if not document.file:
        raise ValueError("Document has no attached file.")
    extension = Path(document.file.name).suffix.lower()
    document.file.open("rb")
    try:
        file_bytes = document.file.read()
    finally:
        document.file.close()

    if extension == ".pdf":
        return extract_pdf(file_bytes)
    if extension == ".docx":
        return extract_docx(file_bytes)
    if extension == ".txt":
        return extract_txt(file_bytes)
    raise ValueError("Unsupported document format.")


def _split_text(text, chunk_size=1000, overlap=200):
    if chunk_size <= 0:
        raise ValueError("Chunk size must be positive.")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("Overlap must be smaller than chunk size.")

    chunks, start = [], 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            split_at = text.rfind(" ", start, end)
            if split_at > start + chunk_size // 2:
                end = split_at
        value = text[start:end].strip()
        if value:
            chunks.append(value)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def chunk_document_pages(text, chunk_size=1000, overlap=200):
    # PDF extraction embeds page markers. Preserve page number in each chunk.
    marker = re.compile(r"--- Page (\d+) ---")
    matches = list(marker.finditer(text))
    if not matches:
        return [(chunk, None) for chunk in _split_text(text, chunk_size, overlap)]

    result = []
    for index, match in enumerate(matches):
        page_number = int(match.group(1))
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        page_text = text[match.end():end].strip()
        result.extend((chunk, page_number) for chunk in _split_text(page_text, chunk_size, overlap))
    return result


def chunk_text(text, chunk_size=1000, overlap=200):
    return [chunk for chunk, _ in chunk_document_pages(text, chunk_size, overlap)]


def create_document_chunks(document, chunk_size=1000, overlap=200):
    if not document.extracted_text:
        raise ValueError("Document has no extracted text.")
    chunks = chunk_document_pages(document.extracted_text, chunk_size=chunk_size, overlap=overlap)
    if not chunks:
        raise ValueError("Document contains no chunkable text.")

    with transaction.atomic():
        DocumentChunk.objects.filter(document=document).delete()
        DocumentChunk.objects.bulk_create([
            DocumentChunk(
                document=document,
                chunk_index=index,
                content=content,
                page_number=page_number,
            )
            for index, (content, page_number) in enumerate(chunks)
        ])
    return len(chunks)
