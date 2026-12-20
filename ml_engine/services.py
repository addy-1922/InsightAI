import re
import numpy as np
from sklearn.decomposition import NMF
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

CATEGORIES = {
    "research_paper": "abstract methodology literature review experiment results references academic research",
    "resume": "work experience education skills projects certifications career candidate employment",
    "invoice": "invoice bill amount due tax subtotal payment vendor customer quantity",
    "report": "executive summary findings analysis recommendations performance metrics report",
    "legal_document": "agreement contract terms conditions parties obligations liability clause",
    "technical_documentation": "installation configuration API endpoint code software developer technical guide",
}


def extract_keywords(text, limit=12):
    clean = re.sub(r"\s+", " ", text or "").strip()
    if len(clean) < 30:
        return []
    vectorizer = TfidfVectorizer(
        stop_words="english", ngram_range=(1, 2),
        max_features=1000, token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z0-9_-]{2,}\b"
    )
    try:
        matrix = vectorizer.fit_transform([clean])
    except ValueError:
        return []
    scores = matrix.toarray()[0]
    terms = vectorizer.get_feature_names_out()
    order = np.argsort(scores)[::-1][:limit]
    return [{"keyword": str(terms[i]), "score": round(float(scores[i]), 4)} for i in order if scores[i] > 0]


def classify_document(text):
    clean = re.sub(r"\s+", " ", text or "").strip()
    if len(clean) < 30:
        return {"label": "unknown", "confidence": 0.0, "scores": {}}
    labels = list(CATEGORIES)
    corpus = [CATEGORIES[label] for label in labels] + [clean]
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    matrix = vectorizer.fit_transform(corpus)
    scores = cosine_similarity(matrix[-1], matrix[:-1])[0]
    ranked = np.argsort(scores)[::-1]
    best = int(ranked[0])
    return {
        "label": labels[best],
        "confidence": round(float(scores[best]), 4),
        "method": "TF-IDF cosine similarity against category descriptions",
        "scores": {labels[i]: round(float(scores[i]), 4) for i in ranked}
    }


def compare_documents(document_a, document_b):
    chunks_a = list(document_a.chunks.filter(embedding__isnull=False))
    chunks_b = list(document_b.chunks.filter(embedding__isnull=False))
    if chunks_a and chunks_b:
        a = np.mean(np.asarray([c.embedding for c in chunks_a], dtype=np.float32), axis=0).reshape(1, -1)
        b = np.mean(np.asarray([c.embedding for c in chunks_b], dtype=np.float32), axis=0).reshape(1, -1)
        score = float(cosine_similarity(a, b)[0][0])
        method = "Cosine similarity of mean semantic embeddings"
    else:
        text_a = document_a.extracted_text or ""
        text_b = document_b.extracted_text or ""
        if not text_a or not text_b:
            raise ValueError("Both documents must be processed before comparison.")
        vectorizer = TfidfVectorizer(stop_words="english")
        matrix = vectorizer.fit_transform([text_a, text_b])
        score = float(cosine_similarity(matrix[0], matrix[1])[0][0])
        method = "TF-IDF cosine similarity (embeddings unavailable)"
    return {
        "similarity": round(score, 4),
        "similarity_percent": round(score * 100, 2),
        "method": method
    }


def extract_topics(text, topic_count=4):
    paragraphs = [
        part.strip()
        for part in re.split(r"\n{2,}|(?<=[.!?])\s+", text or "")
        if len(part.strip()) > 35
    ]
    if len(paragraphs) < 2:
        return []
    paragraphs = paragraphs[:100]
    vectorizer = TfidfVectorizer(
        stop_words="english", max_features=1500,
        ngram_range=(1, 2), token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z0-9_-]{2,}\b"
    )
    try:
        matrix = vectorizer.fit_transform(paragraphs)
    except ValueError:
        return []
    if matrix.shape[1] < 2:
        return []
    components = min(topic_count, matrix.shape[0], matrix.shape[1])
    if components < 2:
        return []
    model = NMF(n_components=components, init="nndsvda", random_state=42, max_iter=300)
    model.fit(matrix)
    terms = vectorizer.get_feature_names_out()
    topics = []
    for index, weights in enumerate(model.components_):
        top_indices = np.argsort(weights)[::-1][:6]
        keywords = [str(terms[i]) for i in top_indices if weights[i] > 0]
        if keywords:
            topics.append({"topic": index + 1, "keywords": keywords})
    return topics
