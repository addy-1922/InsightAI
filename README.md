# InsightAI (`django-production-upgrade`)

Research and document intelligence platform built with **Python**, **Django**, **Django REST Framework**, **PostgreSQL**, **Sentence Transformers**, **PyTorch**, **scikit-learn**, and **Ollama** (with optional Anthropic support via `LLM_PROVIDER=anthropic`).

## Key Features

- **Authentication & Identity**: JWT register, login, refresh token rotation, logout blacklisting (`/api/auth/logout/`), and user profile (`/api/auth/me/`) with scoped auth rate limiting.
- **Document Library**: Upload PDF, DOCX, and TXT files (10 MB max) with binary magic-byte validation, sanitized UUID-prefixed filenames, search/status filtering (`?search=`, `?status=`), and atomic text chunking with page references.
- **Semantic Indexing & Search**: 384-dim embeddings via Sentence Transformers (`all-MiniLM-L6-v2`, configurable with `EMBEDDING_MODEL_NAME`), saved via `bulk_update`, searched via cosine similarity.
- **Grounded RAG Q&A**: Default **Ollama** integration (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT`) with source citations and transactional conversation persistence (failed LLM calls do not create orphan conversations).
- **ML Insights & Dashboard**: TF-IDF category classification, keyword extraction, NMF topic discovery, document comparison (mean embeddings with TF-IDF fallback), and `/api/ml/dashboard/` usage metrics.
- **API Docs & Health Check**: OpenAPI schema at `/api/schema/`, Swagger UI at `/api/docs/`, and health check at `/api/health/`.

## Local Setup

```bash
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Generate a secret key and paste into DJANGO_SECRET_KEY in .env:
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
python manage.py migrate
python manage.py check
python manage.py test
python manage.py runserver
```

### With Ollama (Local LLM)

```bash
ollama pull llama3.2:3b
ollama serve
```

## Docker Compose (PostgreSQL + Django + Optional Ollama)

```bash
cp .env.example .env
docker compose up --build
# To also run Ollama inside Docker:
docker compose --profile ollama up --build
docker compose exec ollama ollama pull llama3.2:3b
```

## Render Deployment

The included `render.yaml` provisions a managed PostgreSQL database (`insightai-db`), sets `DATABASE_URL` and `DB_SSL_REQUIRE=True`, runs migrations and `collectstatic` at startup in `Dockerfile`, and checks `/api/health/`.

Set `OLLAMA_BASE_URL` (reachable remote Ollama server) or set `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` in the Render dashboard.
