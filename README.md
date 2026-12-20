# InsightAI

Research and document intelligence platform built with **Python 3.12**, **Django 5.2 LTS**, **Django REST Framework**, **PostgreSQL**, **Sentence Transformers**, **PyTorch**, **scikit-learn**, and **Ollama** (with optional Anthropic support via `LLM_PROVIDER=anthropic`).

## Key Features

- **Authentication & Identity**: JWT register, login, refresh token rotation, logout blacklisting (`/api/auth/logout/`), and user profile (`/api/auth/me/`) with scoped auth rate limiting.
- **Persistent Document Library**: Upload PDF, DOCX, and TXT files (10 MB max) with binary magic-byte validation, sanitized UUID-prefixed filenames, search/status filtering (`?search=`, `?status=`), and atomic text chunking with page references.
- **Semantic Indexing & Search**: Sentence Transformers embeddings (`all-MiniLM-L6-v2`, configurable via `EMBEDDING_MODEL_NAME`), saved via `bulk_update`, searched via cosine similarity.
- **Grounded RAG Q&A**: Default **Ollama** integration with source citations, transactional conversation persistence (failed LLM calls never create orphan conversations), and **`GET /api/rag/status/`** connectivity check.
- **ML Insights & Dashboard**: TF-IDF category classification, keyword extraction, NMF topic discovery, document comparison (mean embeddings with TF-IDF fallback), and **`GET /api/ml/dashboard/`**.
- **API Docs & Health Check**: OpenAPI schema at `/api/schema/`, Swagger UI at `/api/docs/`, and health check at `/api/health/`.

## Local Setup (Python 3.12 + Django 5.2 LTS)

```bash
python3.12 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Generate a secret key and paste into DJANGO_SECRET_KEY in .env:
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py check
python manage.py test
python manage.py runserver
```

## Production Document Storage (Render)

Render containers use an ephemeral filesystem—local `media/` files disappear on every restart or redeploy. To prevent silent data loss, `config/settings.py` **refuses to start** when `DJANGO_DEBUG=False` with the default ephemeral `MEDIA_ROOT` unless you configure persistent storage:

1. **Recommended (works on Render Free & Paid plans): S3-compatible object storage** (AWS S3, Cloudflare R2, Backblaze B2, Supabase Storage, or MinIO)
   - Set `STORAGE_BACKEND=s3`
   - Set `AWS_STORAGE_BUCKET_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_S3_REGION_NAME`, and (for non-AWS providers) `AWS_S3_ENDPOINT_URL`
   - Files are stored privately (`default_acl="private"`) with signed expiring URLs (`querystring_auth=True`).
2. **Alternative (Render paid plans `starter`+): Persistent Disk**
   - Attach a Render disk mounted at `/var/data`
   - Set `STORAGE_BACKEND=filesystem` and `MEDIA_ROOT=/var/data/media`

## Production Ollama Connectivity

`http://localhost:11434` only works on the machine running Ollama—on Render, `localhost` points to the Django container itself and cannot reach your laptop or another server. `config/settings.py` and `rag/services.py` **reject loopback URLs (`localhost`, `127.0.0.1`, `::1`, `0.0.0.0`) when `DJANGO_DEBUG=False`**.

- **Docker Compose**: Uses internal service DNS `OLLAMA_BASE_URL=http://ollama:11434`.
  ```bash
  docker compose --profile ollama up --build
  docker compose exec ollama ollama pull llama3.2:3b
  ```
- **Render / Cloud Production**:
  - Host Ollama on a dedicated GPU/CPU VM, private network service, or HTTPS reverse proxy.
  - Set `OLLAMA_BASE_URL=https://your-ollama-host.example.com` and `OLLAMA_MODEL=llama3.2:3b`.
  - If your proxy requires Bearer auth, set `OLLAMA_API_KEY`.
  - Verify connectivity via `GET /api/rag/status/` (authenticated).

## Render Deployment

`render.yaml` provisions a managed PostgreSQL database (`insightai-db`), wires `DATABASE_URL` and `DB_SSL_REQUIRE=True`, configures `STORAGE_BACKEND=s3`, enforces remote `OLLAMA_BASE_URL`, runs migrations and `collectstatic` at container startup, and checks `/api/health/`.

Before going live, run locally or in CI:

```bash
python manage.py check --deploy
python manage.py makemigrations --check --dry-run
python manage.py test
```
