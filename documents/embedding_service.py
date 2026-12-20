import os

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from .models import DocumentChunk

_model = None
_model_name = None


def get_embedding_model():
    global _model, _model_name

    configured = os.getenv("EMBEDDING_MODEL_NAME", "all-MiniLM-L6-v2").strip() or "all-MiniLM-L6-v2"
    if _model is None or _model_name != configured:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(configured)
        _model_name = configured

    return _model


def generate_embeddings(document):
    chunks = list(DocumentChunk.objects.filter(document=document).order_by("chunk_index"))
    if not chunks:
        raise ValueError("No chunks found. Process and chunk the document first.")

    model = get_embedding_model()
    vectors = model.encode(
        [chunk.content for chunk in chunks],
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    for chunk, vector in zip(chunks, vectors):
        chunk.embedding = vector.astype(float).tolist()

    DocumentChunk.objects.bulk_update(chunks, ["embedding"], batch_size=100)
    return len(chunks)


def get_embedding_dimensions(document):
    chunk = DocumentChunk.objects.filter(document=document, embedding__isnull=False).first()
    if chunk and isinstance(chunk.embedding, list):
        return len(chunk.embedding)
    return 384


def search_similar_chunks(document, query, top_k=3):
    if not query or not query.strip():
        raise ValueError("Search query cannot be empty.")
    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20.")

    chunks = list(
        DocumentChunk.objects.filter(
            document=document, embedding__isnull=False
        ).order_by("chunk_index")
    )
    if not chunks:
        raise ValueError("No embedded chunks found. Generate embeddings first.")

    model = get_embedding_model()
    query_vector = model.encode(
        [query], convert_to_numpy=True, normalize_embeddings=True
    )
    matrix = np.asarray([chunk.embedding for chunk in chunks], dtype=np.float32)
    scores = cosine_similarity(query_vector, matrix)[0]
    ranked = np.argsort(scores)[::-1][:top_k]

    return [{
        "chunk_id": chunks[i].id,
        "chunk_index": chunks[i].chunk_index,
        "content": chunks[i].content,
        "page_number": chunks[i].page_number,
        "similarity_score": round(float(scores[i]), 4),
    } for i in ranked]
