import os

import numpy as np
from google import genai
from google.genai import types

from .models import DocumentChunk


EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768

_client = None


class EmbeddingServiceError(ValueError):
    """Raised when Gemini embeddings cannot be generated or used."""


def get_embedding_client():
    global _client

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise EmbeddingServiceError(
            "GEMINI_API_KEY is not configured. Add it to your environment variables."
        )

    if _client is None:
        try:
            _client = genai.Client(api_key=api_key)
        except Exception as error:
            raise EmbeddingServiceError(
                f"Could not initialize the Gemini embedding client: {error}"
            ) from error

    return _client


def _embed_text(text, task_type):
    if not text or not text.strip():
        raise EmbeddingServiceError("Cannot generate an embedding for empty text.")

    try:
        response = get_embedding_client().models.embed_content(
            model=EMBEDDING_MODEL,
            contents=text,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=EMBEDDING_DIMENSIONS,
            ),
        )
        if not response.embeddings or not response.embeddings[0].values:
            raise EmbeddingServiceError("Gemini returned an empty embedding.")

        vector = np.asarray(response.embeddings[0].values, dtype=np.float32)
        if vector.shape != (EMBEDDING_DIMENSIONS,):
            raise EmbeddingServiceError(
                f"Unexpected embedding size: {vector.size}; "
                f"expected {EMBEDDING_DIMENSIONS}."
            )

        # Normalize vectors so their dot product is cosine similarity.
        norm = np.linalg.norm(vector)
        if norm == 0:
            raise EmbeddingServiceError("Gemini returned a zero-length embedding.")
        vector /= norm
        return vector
    except EmbeddingServiceError:
        raise
    except Exception as error:
        raise EmbeddingServiceError(
            f"Gemini embedding request failed: {error}"
        ) from error


def generate_embeddings(document):
    chunks = list(
        DocumentChunk.objects.filter(document=document).order_by("chunk_index")
    )
    if not chunks:
        raise EmbeddingServiceError(
            "No chunks found. Process and chunk the document first."
        )

    # Process one chunk per API request to keep application memory usage low.
    for chunk in chunks:
        vector = _embed_text(chunk.content, "RETRIEVAL_DOCUMENT")
        chunk.embedding = vector.tolist()
        chunk.save(update_fields=["embedding"])

    return len(chunks)


def search_similar_chunks(document, query, top_k=3):
    if not query or not query.strip():
        raise EmbeddingServiceError("Search query cannot be empty.")
    if not 1 <= top_k <= 20:
        raise EmbeddingServiceError("top_k must be between 1 and 20.")

    all_chunks_count = DocumentChunk.objects.filter(document=document).count()
    chunks = list(
        DocumentChunk.objects.filter(
            document=document, embedding__isnull=False
        ).order_by("chunk_index")
    )
    if not chunks:
        raise EmbeddingServiceError(
            "No embedded chunks found. Generate embeddings first."
        )
    if len(chunks) != all_chunks_count:
        raise EmbeddingServiceError(
            "Some chunks do not have embeddings. Regenerate embeddings for this document."
        )

    matrix = np.asarray([chunk.embedding for chunk in chunks], dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[1] != EMBEDDING_DIMENSIONS:
        raise EmbeddingServiceError(
            "This document contains embeddings from an older model. "
            "Regenerate embeddings for this document before searching."
        )

    query_vector = _embed_text(query, "RETRIEVAL_QUERY")
    scores = matrix @ query_vector
    ranked = np.argsort(scores)[::-1][:top_k]

    return [{
        "chunk_id": chunks[i].id,
        "chunk_index": chunks[i].chunk_index,
        "content": chunks[i].content,
        "page_number": chunks[i].page_number,
        "similarity_score": round(float(scores[i]), 4)
    } for i in ranked]
