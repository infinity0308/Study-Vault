<p align="center">
  <img src="static/icons/studyvault-icon.png" alt="StudyVault logo" width="96">
</p>

# StudyVault

A personal study chat that answers questions **only from your own PDF notes**, with the exact cited passages shown beside every answer. No landing page, no sign-in — open it and ask.

Upload lecture notes or textbooks, then chat with them: answers are retrieved from your documents (never from general knowledge), every grounded answer links to its source pages in a margin-notes panel, and math renders properly (KaTeX).

## Features

- **Chat-first, single-user** — the root URL is the chat. Personal mode signs in one local account automatically; there is no login page or user switching.
- **Scoped retrieval** — search everything, one collection, or a single document (composer scope menu).
- **Collections** — group PDFs by course/topic and ask across a collection.
- **Conversations** — history in the sidebar with search (Ctrl+K), rename, and delete.
- **Formatted answers** — markdown tables, lists, links, code, and LaTeX math (`$…$`, `$$…$$`, `\(…\)`, `\[…\]`).
- **Document preview** — extracted text by page, with size/page/chunk metadata.
- **Local-first storage** — PDFs live in local media storage by default (persistent Docker volume); Cloudflare R2 is optional.
- **Pluggable AI providers** — embeddings and answer generation are configured independently (Google, Hugging Face, Ollama, OpenAI-compatible, or offline mock).

## Quick start (Docker)

Requires Docker with Compose v2.

```bash
cp .env.example .env
```

Edit `.env` — at minimum set a real secret and your Google AI Studio key:

```env
DEBUG=True
SECRET_KEY=<generate one: python3 -c "import secrets; print(secrets.token_urlsafe(50))">
PERSONAL_MODE=True

GEMMA_API_KEY=<your Google AI Studio key>
LLM_PROVIDER=google_gemma
GEMMA_MODEL=gemini-2.5-flash
EMBEDDING_PROVIDER=google_genai
EMBEDDING_MODEL=gemini-embedding-001
EMBEDDING_DIMENSION=768
```

Then start the stack:

```bash
docker compose up -d --build
```

Open **http://localhost:8088** (or **https://localhost:8443** — self-signed certificate, accept the browser warning once). Upload a PDF, wait for it to show *Ready*, and ask a question.

> Compose overrides the database, Redis, Celery, and Qdrant URLs internally, so the SQLite/Redis/Qdrant values in `.env` only matter for host-only runs.

### Resetting all data

```bash
docker compose down -v   # deletes Postgres, Qdrant, media, Redis volumes
docker compose up -d --build
```

This is destructive: documents, conversations, and vectors are gone.

## Local development (without Docker)

Requires Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env   # then apply the Google/personal settings from Quick start,
                       # and set DATABASE_URL=sqlite:///db.sqlite3
python manage.py migrate
python manage.py runserver   # http://127.0.0.1:8000
```

Notes for host-only runs:

- Set `CELERY_TASK_ALWAYS_EAGER=True` if you don't run Redis + a worker locally; ingestion then runs inline (upload code also falls back to synchronous ingestion if dispatch fails).
- `QDRANT_URL=:memory:` works for quick tests but loses vectors on restart.
- For offline work, set `EMBEDDING_PROVIDER=mock` and `LLM_PROVIDER=mock` — no API keys needed.

## Configuration

All configuration is via `.env` (see [`.env.example`](.env.example) for the full template). `.env` is git-ignored — never commit it.

| Area | Key variables |
|---|---|
| Core | `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` |
| Personal mode | `PERSONAL_MODE=True`, `PERSONAL_USERNAME=personal` (single auto-signed-in account) |
| Database | `DATABASE_URL` (SQLite locally; Compose injects Postgres) |
| Tasks | `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `CELERY_TASK_ALWAYS_EAGER` |
| Vectors | `QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_COLLECTION_NAME` |
| Storage | Local by default. Optional R2: `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`, `R2_ENDPOINT_URL` — filled values switch uploads to the bucket; blank/absent keeps local media storage. |
| AI | `LLM_PROVIDER`, `EMBEDDING_PROVIDER`, `EMBEDDING_DIMENSION` + per-provider keys/models below |
| Ports (Docker) | `NGINX_HTTP_PORT` (default `8088`), `NGINX_HTTPS_PORT` (default `8443`) |

## AI providers

Embeddings and answer generation are independent settings:

| Service | Provider (`.env`) | Models / endpoint |
|---|---|---|
| Embeddings | `google_genai` | `gemini-embedding-001` (768-dim at default settings) |
| | `huggingface` | HF Inference Providers router, e.g. `sentence-transformers/all-MiniLM-L6-v2` (384-dim) |
| | `ollama` | `nomic-embed-text`, `all-minilm`, … |
| | `mock` | Deterministic offline vectors (tests/dev) |
| LLM | `google_gemma` | `gemini-2.5-flash`, `gemma-2-9b-it` |
| | `huggingface` | HF router chat completions, e.g. `meta-llama/Llama-3.1-8B-Instruct` |
| | `openai` | OpenAI or compatible endpoints (Groq, OpenRouter, …) |
| | `ollama` | `llama3.2`, `mistral`, `gemma2`, … |
| | `mock` | Grounded heuristic provider (tests/dev) |

Google (above) is the configuration this repo is exercised with. Notes:

- **`EMBEDDING_DIMENSION` must match the embedding model.** Switching models/dimensions requires deleting the old Qdrant collection and re-ingesting documents.
- **Google free tier:** embeddings are limited to 30,000 tokens/minute. Large PDFs ingest over several minutes (the worker retries with backoff); if a document lands on *Failed* with a quota message, wait a minute and use **Retry**.
- **Hugging Face router** calls are billed — without a payment method/credits at huggingface.co/settings/billing they fail with HTTP 402.
- In Docker, a host-side Ollama must be addressed as `http://host.docker.internal:11434`.

## How it works

1. **Upload** a PDF (Documents page or the composer attach button). The original is stored locally (or in R2 if configured) and a `QUEUED` document record is created.
2. **Ingestion** (Celery worker): text is extracted page-by-page with PyMuPDF, split into chunks with page tracking, embedded, and indexed in Qdrant. The document becomes `READY` (or `FAILED` with a reason — e.g. scanned PDFs without a text layer aren’t supported).
3. **Asking:** the question is embedded, searched in Qdrant scoped to your ready documents (optionally narrowed to a collection/document), and the retrieved passages are sent to the LLM with strict grounding instructions. If the passages don’t cover the question, the answer says so instead of guessing.
4. **Sources panel:** cited passages with document titles and page numbers appear beside the answer; clicking through opens the document preview.

## Project layout

```
apps/        Django apps: core (health, personal-mode middleware), accounts (auth API),
             library (documents/collections + HTML pages), ingestion (Celery tasks),
             assistant (chat pages + ask/conversations API)
services/    Provider implementations: embeddings/, llm/, vector_store/, storage/, pdf/
config/      Django settings, URLs, Celery app
templates/   Server-rendered UI (chat shell, documents, collections, preview)
static/      styles.css, icons/, vendor/katex/
tests/       pytest suite (API, views, providers, e2e workflow)
scripts/     init-ssl.sh (production Let's Encrypt flow)
nginx/       Reverse-proxy config (HTTP + local HTTPS)
compose.yaml Docker Compose stack: web, worker, db, redis, qdrant, nginx, certbot
```

## Testing

```bash
pip install -r requirements.txt
pytest
```

The suite (55 tests) covers the REST APIs, views, provider clients (HTTP mocked), ingestion, and a full upload → ask workflow. Tests force mock AI providers, in-memory Qdrant, and eager Celery via `tests/conftest.py`, so they need no keys or services.

## Deployment notes

- **Production checklist:** `DEBUG=False`, a fresh random `SECRET_KEY`, correct `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS` for your domain, and change the example Postgres password (`studyvault_secure_password`) hardcoded in `compose.yaml` (service env + `DATABASE_URL`).
- **HTTPS:** for a real domain, `./scripts/init-ssl.sh <domain> <email>` issues a Let’s Encrypt certificate and rewires nginx. For local use, generate a self-signed cert for `localhost`/`127.0.0.1` into `certbot/conf/live/localhost/` — nginx already serves it on the HTTPS port (setup details in `DEPLOYMENT_INSTRUCTIONS.md`).
- **Personal mode is single-user by design.** Don’t expose an instance publicly without putting your own auth/reverse-proxy protection in front of it; `/admin/` still requires a real admin login.
- Rotate any API key that was ever shared in chat/tickets; keys live only in `.env`.

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| Document stuck *Failed* with a quota message | Google free-tier embed limit — wait a minute, then **Retry** (large PDFs take minutes by design). |
| Upload returns 201 but document never becomes Ready | Worker not running (`docker compose ps`); check `docker compose logs worker`. |
| `502` after recreating `web` | Stale nginx upstream — reload it: `docker compose exec nginx nginx -s reload`. (Config now resolves `web` at request time, so this should self-heal.) |
| Port already in use | Set `NGINX_HTTP_PORT`/`NGINX_HTTPS_PORT` in `.env` to free ports. |
| Dimension mismatch errors after switching embedding model | Delete the Qdrant collection/volume, fix `EMBEDDING_DIMENSION`, re-ingest. |
| Scanned/image-only PDF fails | PDFs need an extractable text layer (`FAILED / SCANNED_PDF`). |

## Further reading

- [Deployment instructions](DEPLOYMENT_INSTRUCTIONS.md)
- [Architecture](docs/ARCHITECTURE.md) · [REST API](docs/API_SPEC.md) · [Data model](docs/DATA_MODEL.md)
- [Ingestion and RAG](docs/INGESTION_AND_RAG.md) · [UI/UX](docs/UI_UX.md) · [Security](docs/SECURITY.md)
- [Model/API setup](docs/API_AND_MODEL_SETUP.md) · [Testing](docs/TESTING.md) · [Decisions](docs/DECISIONS.md)
