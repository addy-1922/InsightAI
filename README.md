# InsightAI
### AI-Powered Research & Document Intelligence Platform

InsightAI helps users turn documents into searchable knowledge. Upload a PDF, DOCX, or TXT file, explore its contents with semantic search, and ask questions using AI-powered retrieval-augmented generation (RAG).

## What It Does

- **Upload and manage documents** — Keep your documents organized in a personal library.
- **Extract text intelligently** — Process PDF, DOCX, and TXT files into readable content, with PDF page references.
- **Semantic search** — Find relevant information by meaning, not just exact keywords.
- **Ask questions with AI** — Get answers grounded in your uploaded documents, with source chunk and page references.
- **Continue conversations** — Keep document-related question-and-answer history.
- **Discover document insights** — Explore keyword extraction, category matching, and document comparison.
- **Secure access** — User authentication and protected document access.
- **Web dashboard** — Use document workflows through a responsive browser interface.

## How It Works

1. Upload a document.
2. Extract its text and divide it into searchable chunks.
3. Generate semantic embeddings for the chunks.
4. Search for relevant passages or ask a question.
5. Receive an AI-generated response grounded in the retrieved document content.

## Technology Stack

| Area | Technologies |
|---|---|
| Backend | Python, Django, Django REST Framework |
| Authentication | JSON Web Tokens (JWT) |
| Document processing | PyMuPDF, python-docx |
| Embeddings | Sentence Transformers, PyTorch |
| Semantic retrieval | Cosine similarity |
| AI question answering | Retrieval-Augmented Generation (RAG), Ollama |
| Machine learning | scikit-learn, TF-IDF |
| Frontend | Responsive web dashboard |
| API documentation | drf-spectacular |

## Key Capabilities

- Document upload, processing, chunking, and indexing
- Embedding-based semantic search
- Context-aware question answering with source references
- Document analysis and comparison
- REST API for authentication and document workflows

## Project

**Repository:** [github.com/addy-1922/InsightAI](https://github.com/addy-1922/InsightAI)

---

*InsightAI — Making documents easier to understand, search, and explore.*
