# InsightAI
### Research & Document Intelligence Platform

InsightAI is a document intelligence platform built with **Django** and **Django REST Framework**. It turns uploaded files into searchable knowledge using text extraction, semantic embeddings, retrieval-augmented generation (RAG), and lightweight machine-learning insights.

## Overview

Upload a document, process its contents, create semantic embeddings, and ask questions grounded in the document. Each user's document library and conversations are kept separate.

## Key Features

- **Document management:** Upload PDF, DOCX, and TXT files (10 MB limit) to a private per-user library.
- **Text extraction:** Extract document text and split it into overlapping chunks; retain PDF page references.
- **Semantic indexing:** Generate 384-dimensional embeddings with Sentence Transformers (`all-MiniLM-L6-v2`).
- **Semantic search:** Retrieve relevant document chunks using cosine similarity.
- **AI question answering:** Ask document-grounded questions through Ollama-powered RAG, with source chunk/page references.
- **Conversation history:** Keep and retrieve conversations associated with documents.
- **ML insights:** Explore TF-IDF-based category matching, keyword extraction, and document comparison.
- **Authentication and API:** JWT authentication, Django admin, and API throttling.
- **Web interface:** Responsive browser dashboard for document workflows.

## Technology Stack

| Area | Technologies |
|---|---|
| Backend | Python, Django, Django REST Framework |
| Authentication | JSON Web Tokens (JWT) |
| Document processing | PyMuPDF, python-docx |
| Embeddings | Sentence Transformers, PyTorch |
| Search | Cosine similarity |
| RAG / LLM | Ollama |
| ML insights | scikit-learn, TF-IDF |
| API documentation | drf-spectacular |
| Static files / server | WhiteNoise, Gunicorn |
| Local database | SQLite |

## Getting Started

### Prerequisites

- Python version compatible with the packages in `requirements.txt`.
- Git.
- Ollama for AI-generated answers (optional for document upload, processing, embeddings, semantic search, and ML insights).

### 1. Clone the repository

```bash
git clone https://github.com/addy-1922/InsightAI.git
cd InsightAI
```

### 2. Create and activate a virtual environment (Windows)

```cmd
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> PyTorch and Sentence Transformers can be sensitive to Python and platform versions. If installation fails, use a Python version for which compatible wheels are available for the dependencies in `requirements.txt`.

### 3. Configure environment variables

Create your local environment file:

```cmd
copy .env.example .env
```

Generate a strong Django secret key:

```cmd
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Add the generated value to `.env`:

```env
DJANGO_SECRET_KEY=your-generated-secret-key
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost
CSRF_TRUSTED_ORIGINS=
CORS_ALLOWED_ORIGINS=
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2:3b
```

**Security:** Never commit `.env` or paste a real secret key into this README or GitHub. The repository's `.gitignore` excludes `.env`. For deployment, configure `DJANGO_SECRET_KEY` and the other required values in your hosting provider's environment-variable settings.

### 4. Set up the database and run the server

```cmd
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/).

## Ollama Configuration

Install and start [Ollama](https://ollama.com/), then download the default model:

```bash
ollama pull llama3.2:3b
ollama list
```

The default Ollama endpoint is `http://localhost:11434`. Change `OLLAMA_MODEL` in your environment if you use a different model. For a deployed application, Ollama must run on a service reachable by the application; your development machine's localhost is not reachable from a remote server.

## How the Document Workflow Works

1. Register and log in to obtain a JWT access token.
2. Upload a PDF, DOCX, or TXT file.
3. Process the document to extract its text.
4. Create overlapping text chunks.
5. Generate embeddings for those chunks.
6. Search semantically or ask a question using the RAG endpoint.

The dashboard's **Process + Index** action runs the processing, chunking, and embedding steps in sequence.

## API Reference

Except for registration, login, token refresh, and the web dashboard, API endpoints require a JWT access token:

```http
Authorization: Bearer <access_token>
```

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/auth/register/` | Create an account |
| POST | `/api/auth/login/` | Obtain JWT tokens |
| POST | `/api/auth/token/refresh/` | Refresh an access token |
| GET / POST | `/api/documents/` | List or upload documents |
| GET / DELETE | `/api/documents/{id}/` | Retrieve or delete an owned document |
| POST | `/api/documents/{id}/process/` | Extract document text |
| POST | `/api/documents/{id}/chunks/` | Create text chunks |
| POST | `/api/documents/{id}/embeddings/` | Generate embeddings |
| POST | `/api/documents/{id}/search/` | Search document chunks |
| POST | `/api/rag/documents/{id}/ask/` | Ask a question about a document |
| GET | `/api/rag/conversations/` | List conversations |
| GET / DELETE | `/api/rag/conversations/{id}/` | Retrieve or delete a conversation |
| GET | `/api/ml/documents/{id}/analyze/` | Get category, keyword, and document insights |
| POST | `/api/ml/documents/compare/` | Compare two owned documents |

### Example RAG request

```json
{
  "question": "What are the main findings?",
  "top_k": 4
}
```

Pass `conversation_id` when continuing an existing conversation.

## Deployment

The repository includes a `Procfile` with this WSGI start command:

```bash
gunicorn config.wsgi:application
```

Linux build steps are provided in `build.sh`.

Before deploying publicly:

- Set `DJANGO_DEBUG=False`.
- Configure a strong `DJANGO_SECRET_KEY` through the hosting provider's environment variables.
- Set `DJANGO_ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` for the deployed domain.
- Use HTTPS.
- Configure PostgreSQL and persistent/object storage for uploaded documents.
- Make the Ollama service reachable from the application, or configure an authenticated inference provider.
- Run Django's deployment checks and the automated test suite.

The default database is SQLite and uploaded files are stored on the local filesystem. These are suitable for simple local development, but ephemeral hosting filesystems can lose data during restarts or redeployments. Configure persistent storage and a production database before relying on the deployed service for user data.

## Current Limitations

- Scanned or image-only PDFs need OCR; current extraction reads embedded PDF text.
- DOCX and TXT chunks do not have physical page numbers; PDF page references are retained.
- Category matching is a TF-IDF similarity baseline, not a supervised classifier trained on a labelled dataset.
- Keyword extraction uses TF-IDF; topic modelling or clustering can be added with a representative document corpus.
- AI question answering requires Ollama to be running and the configured model to be available.

## Production Readiness Checklist

- [ ] Set `DJANGO_DEBUG=False`.
- [ ] Configure `DJANGO_SECRET_KEY` as a host environment variable.
- [ ] Configure `DJANGO_ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.
- [ ] Enable HTTPS and secure deployment settings.
- [ ] Configure PostgreSQL.
- [ ] Configure persistent media/object storage and backups.
- [ ] Configure a reachable, secured LLM inference service.
- [ ] Run `python manage.py check --deploy`.
- [ ] Run automated tests against the deployment configuration.

---

**Repository:** [addy-1922/InsightAI](https://github.com/addy-1922/InsightAI)
