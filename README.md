# InsightAI — Research & Document Intelligence Platform

InsightAI is a Django REST Framework application for uploading documents, extracting text, indexing document chunks with sentence embeddings, semantic retrieval, grounded question answering through Ollama, and lightweight ML-based document insights.

## Features

- JWT registration, login and refresh.
- Private per-user document library.
- PDF, DOCX and TXT uploads (10 MB limit).
- Text extraction and overlapping chunks; PDF page numbers are retained.
- Sentence Transformers embeddings (`all-MiniLM-L6-v2`, 384 dimensions).
- Cosine-similarity semantic search.
- RAG question answering through a locally running Ollama model, with source chunk/page references.
- Conversation history per document.
- TF-IDF document category matching and keyword extraction.
- Semantic document comparison.
- Responsive browser dashboard.
- Django admin, API throttling and environment-based secrets.

## Requirements

- Use the Python environment in which the existing PyTorch and Sentence Transformers packages are working. This codebase was supplied with a Python 3.15 Windows virtual environment; verify wheel availability before rebuilding that environment.
- Ollama for AI answer generation (optional for upload, embeddings, semantic search and ML insights).

## Windows setup

```cmd
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

Set a unique `DJANGO_SECRET_KEY` in `.env` before deployment. Django loads the `.env` file through `python-dotenv`; hosting providers should receive the same values as environment variables.

Generate a key locally (do not paste the generated value into GitHub):

```cmd
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Copy the generated value into your local `.env` as `DJANGO_SECRET_KEY=...`. The `.env` file is excluded by `.gitignore`; keep it out of commits. In AWS or another host, set `DJANGO_SECRET_KEY` in the service's environment-variable settings.

```cmd
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`.

## Ollama setup

Install and start Ollama, then pull the configured model:

```cmd
ollama pull llama3.2:3b
ollama list
```

For lower-memory systems, use a smaller available model and set `OLLAMA_MODEL` accordingly. The default Ollama URL is `http://localhost:11434`.

## API quick reference

All endpoints except registration, login, token refresh and the web dashboard require a JWT access token in the `Authorization: Bearer <access>` header.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register/` | Create account |
| POST | `/api/auth/login/` | Obtain JWT tokens |
| POST | `/api/auth/token/refresh/` | Refresh access token |
| GET/POST | `/api/documents/` | List or upload documents |
| GET/DELETE | `/api/documents/{id}/` | Retrieve or delete owned document |
| POST | `/api/documents/{id}/process/` | Extract text |
| POST | `/api/documents/{id}/chunks/` | Create chunks |
| POST | `/api/documents/{id}/embeddings/` | Generate embeddings |
| POST | `/api/documents/{id}/search/` | Semantic search |
| POST | `/api/rag/documents/{id}/ask/` | Ask document question |
| GET | `/api/rag/conversations/` | List conversations |
| GET/DELETE | `/api/rag/conversations/{id}/` | Retrieve or delete conversation |
| GET | `/api/ml/documents/{id}/analyze/` | Category, keywords and stats |
| POST | `/api/ml/documents/compare/` | Compare two owned documents |

### Upload and index flow

1. Upload using `multipart/form-data` fields `title` and `file`.
2. Call `POST /api/documents/{id}/process/`.
3. Call `POST /api/documents/{id}/chunks/`.
4. Call `POST /api/documents/{id}/embeddings/`.
5. Use semantic search or the RAG endpoint.

The dashboard's **Process + Index** button performs steps 2–4 in sequence.

### RAG request

```json
{
  "question": "What are the main findings?",
  "top_k": 4
}
```

Optionally include `conversation_id` to continue an existing conversation.

## Notes and limitations

- Scanned/image-only PDFs require OCR; current extraction reads embedded PDF text.
- DOCX/TXT chunks do not have physical page numbers. PDF page references are preserved.
- Category matching is a TF-IDF similarity baseline, not a supervised model trained on a labelled corpus.
- Keyword extraction uses TF-IDF. Topic modelling/clustering can be added after collecting representative documents.
- RAG requires Ollama to be running and the selected model to be pulled.
- SQLite is used by default for simple local setup. For production with concurrent users, configure PostgreSQL and persistent media storage.
- Do not commit `.env`, `db.sqlite3`, uploaded documents, model caches, or virtual environments.

## Deployment notes

A WSGI start command is included in `Procfile`:

```bash
gunicorn config.wsgi:application
```

Build steps for a Linux host are in `build.sh`. The default SQLite database and uploaded files live on the local filesystem; a host with ephemeral filesystems will lose them on redeploy/restart. Configure a persistent disk or move to a managed database and object storage before public production use. Ollama must be reachable from the web service; a local Ollama process on a developer laptop is not reachable by a hosted Render instance.

## Production checklist

- Set `DJANGO_DEBUG=False`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`.
- Configure HTTPS, persistent database and media storage.
- Add a production database (PostgreSQL recommended).
- Host Ollama on an accessible private service or replace it with an authenticated hosted inference provider.
- Run `python manage.py check --deploy` and automated tests.
