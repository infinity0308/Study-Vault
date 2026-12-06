# StudyVault — Gemma-powered RAG learning assistant

StudyVault is a responsive learning website where users upload PDF notes, then ask questions answered from those notes using retrieval-augmented generation (RAG).

## Stack
- Python, Django, Django REST Framework
- Google Gemma for answer generation, through a verified supported endpoint/runtime
- Qdrant vector database
- Cloudflare R2 for private original PDFs
- PostgreSQL for application records
- Celery + Redis for background ingestion
- Docker Compose on AWS
- Django templates + responsive CSS; optional HTMX

## Documentation
- [Project description](PROJECT_DESCRIPTION.md)
- [Architecture](ARCHITECTURE.md)
- [REST API](API_SPEC.md)
- [Data model](DATA_MODEL.md)
- [UI/UX](UI_UX.md)
- [Ingestion and RAG](INGESTION_AND_RAG.md)
- [Security](SECURITY.md)
- [Deployment](DEPLOYMENT.md)
- [Implementation plan](IMPLEMENTATION_PLAN.md)
- [Gemma/API setup](API_AND_MODEL_SETUP.md)
- [Testing](TESTING.md)
- [Decisions and open questions](DECISIONS.md)

This is the documentation/specification pack, not the application code itself. Build the application in phases using these files as requirements.

## AI Providers & Environment Configuration

StudyVault supports flexible, independent configuration for both the **Embedding Provider** and **LLM Answer Generation Provider** via `.env`.

### 1. Local Embedding + Online Text Generation (Ollama)

To use a local Ollama model for vector embeddings (e.g. `nomic-embed-text`) and an online/remote Ollama model for question answering (e.g. `llama3.2`):

```env
# Provider Selection
EMBEDDING_PROVIDER=ollama
LLM_PROVIDER=ollama

# Local Ollama Embeddings
OLLAMA_EMBEDDING_BASE_URL=http://localhost:11434    # (Use http://host.docker.internal:11434 in Docker Compose)
OLLAMA_EMBEDDING_MODEL=nomic-embed-text
EMBEDDING_DIMENSION=768

# Online / Remote Ollama Text Generation
OLLAMA_LLM_BASE_URL=https://ollama.your-domain.com  # URL of your online/remote Ollama instance
OLLAMA_LLM_MODEL=llama3.2
OLLAMA_LLM_API_KEY=your_optional_bearer_token       # If your online Ollama endpoint has auth
OLLAMA_TEMPERATURE=0.2
```

### 2. Supported Providers

| Service | Provider Name (`.env`) | Models / Endpoints |
|---|---|---|
| **Embeddings** | `ollama` | Local or remote Ollama models (`nomic-embed-text`, `all-minilm`, etc.) |
| | `google_genai` | Google Gemini embeddings (`gemini-embedding-001`) |
| | `mock` | Deterministic local vectors (for fast offline testing) |
| **LLM (Answering)** | `ollama` | Local or online Ollama models (`llama3.2`, `mistral`, `gemma2`, etc.) |
| | `google_gemma` | Google Gemma/Gemini models (`gemini-2.5-flash`, `gemma-2-9b-it`) |
| | `openai` | OpenAI or OpenAI-compatible endpoints (`gpt-4o-mini`, Groq, OpenRouter) |
| | `mock` | Grounded heuristic mock provider (for testing) |

## Important model note
Do not assume one Gemma API supports both text generation and embeddings. Verify the exact model/runtime and documented operations first. If embeddings are not supported, use a compatible documented embedding model/runtime and keep Gemma for answer generation rather than faking embeddings.
