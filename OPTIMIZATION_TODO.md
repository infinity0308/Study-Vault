# Optimization TODO

Step-by-step procedure per phase. Each item is ticked only after it is
implemented **and** verified (tests / benchmark / browser check).

## Phase 0 — Baseline & instrumentation

- [x] Add `embed_ms`, `search_ms`, `llm_ms` timing fields to `Question` (+ migration) and populate them in the ask view
- [x] Structured ingestion timing logs (duration, pages, chunks, estimated tokens)
- [x] Optional DB query logging (`DB_QUERY_LOG=1`) in settings
- [x] `pg_stat_statements` + slow-query log in Docker Postgres
- [x] `scripts/benchmark.py` (queries + timing per hot endpoint) and record baseline numbers
- [x] Verify: `pytest` green (55 passed), benchmark runs in Docker against real data

Baseline (Docker, warm, median of 5 — pre-optimization):

| Endpoint | Status | Queries | Median ms |
|---|---|---|---|
| `/` | 200 | 11 | 14.4 |
| `/library/` | 200 | 6 | 10.0 |
| `/library/collections/` | 200 | 11 | 7.1 |
| `/api/v1/documents/` | 200 | 6 | 4.3 |
| `/api/v1/conversations/` | 200 | 3 | 3.8 |
| `/api/v1/collections/` | 200 | 6 | 7.4 |
| `/c/<id>/` (conversation detail) | 200 | 26 | 25.5 |
| `/library/documents/<id>/preview/` | 200 | 5 | 6.7 |

## Phase 1 — Quick wins

- [x] Slim `shell_context`: drop unused collections query, nav count via one `.count()`, drop unused annotate
- [x] Dedupe `chat_view` queries (single aggregate for counts, reuse processor data, drop unused context)
- [x] Conversation list API: `select_related("collection")`
- [x] Ask save path: reuse title map + `bulk_create` answer sources
- [x] Fix serializer prefetch-defeating `select_related` (audit usages first)
- [x] Cache Qdrant `ensure_collection` + shared clients
- [x] Preview: extract with an explicit page limit instead of whole PDF
- [x] `CONN_MAX_AGE` / health checks; Celery result expiry + task time limits
- [x] Verify: benchmark re-run (queries/page down), `pytest` green

After Phase 1 (Docker benchmark): `/` 11→7 queries (14.4→5.9 ms), `/c/<id>/` 26→14 (25.5→16.2 ms), `/library/collections/` 11→5, `/api/v1/collections/` 6→3, `/api/v1/documents/` 6→4. Also fixed per-collection count N+1s (annotate) and document→collection fetches in the documents API.

## Phase 2 — Ingestion throughput & quota

- [x] Deterministic chunk IDs (`uuid5(doc, page, text-hash)`) in `PDFChunker`
- [x] Token-aware embed batching in the ingestion task (`EMBED_BATCH_TOKEN_BUDGET`, default 20k)
- [x] Stream embed → upsert per batch; skip already-indexed chunks on retry (`existing_chunk_ids`)
- [x] Qdrant `existing_chunk_ids()` scroll helper (memory + remote clients)
- [x] Tests: deterministic IDs stable across runs; resume skips indexed chunks (mocked store)
- [x] Verify in Docker: fresh upload of a multi-chunk PDF ingests in one run, no FAILED/manual retry

Verified: 3-page upload `QUEUED → READY` in one run (worker log: pages/chunks/est. tokens/duration); pre-deterministic `cs299` points still answer grounded; stale pre-deterministic points are auto-cleared on re-ingest. 58 tests pass.

## Phase 3 — Ask path latency & context budget

- [x] Merge scope-validation queries in ask view (collection-derived IDs skip re-validation)
- [x] Context token budget (`RAG_MAX_CONTEXT_CHARS`): per-(doc,page) cap + cumulative budget, sources = included only
- [x] Populate `embed_ms` / `search_ms` / `llm_ms` (from Phase 0 fields)
- [x] Verify: golden ask still grounded with same sources, `pytest` green, asks measured in browser

Verified in Docker against `cs299`: 200 grounded, 5 sources; latest Question timings — total 2688 ms = embed 821 ms + search 8 ms + LLM 1752 ms.

## Phase 4 — DB & infrastructure

- [x] Proven index from `pg_stat_statements` (expected: `Document(owner, collection, status, -created_at)`) + migration
- [x] LocMem cache config; cache document-preview pages (keyed by doc `updated_at`)
- [x] nginx gzip for text assets
- [x] Gunicorn/Celery concurrency env-tunable (`WEB_CONCURRENCY`, `WEB_THREADS`, `CELERY_CONCURRENCY`)
- [x] Verify: benchmark + preview timing, `pytest` green

Verified: `cs299` preview 1.11s (extract) → 0.03s (cached); `Content-Encoding: gzip` on CSS; index migration applied; 59 tests pass. Also fixed the recurring stale-nginx-upstream 502 permanently (request-time DNS resolution).

## Phase 5 — Frontend weight

- [x] Extract base shell JS to `static/js/shell.js`, library URL via window global
- [x] Extract chat JS to `static/js/chat.js`, SSR data via `application/json` script block
- [x] KaTeX: preload the two most-used woff2 fonts on the chat page
- [x] Verify: full browser audit (38 checks) still passes, `pytest` green

Verified: 38/38 browser audit passes after extraction (scripts stay ordered
classic scripts at body end so page inline scripts still see shell globals;
chat SSR data moved to a JSON block). Two stray `<script>` tags from the first
extraction attempt were caught by the audit and fixed. Also fixed in this
phase: asking while the scoped document is still processing now shows a
"still processing" toast instead of a 400, and the upload flow polls to Ready.

## Phase 6 — Optional scale/cost (evaluated)

- [x] Query-embedding cache — evaluated: DEFERRED. Personal-scale repeat-question rate is low and locmem would fragment across gunicorn workers; revisit if Question logs show repeats (embed is ~0.8s of a ~2.7s ask).
- [x] Answer caching — evaluated: DEFERRED. Correctness risk (stale answers after doc changes) outweighs benefit at this scale; revisit with corpus-version invalidation if repeat rate justifies it.
- [x] Qdrant index tuning — evaluated: DEFERRED. Corpus is a few hundred points (largest doc: 278 chunks); defaults are fine until ~100k chunks.

## Final benchmark (Docker, warm, median of 5)

| Endpoint | Baseline queries | Final queries | Baseline ms | Final ms |
|---|---|---|---|---|
| `/` | 11 | 7 | 14.4 | 5.9 |
| `/library/` | 6 | 6 | 10.0 | 5.9 |
| `/library/collections/` | 11 | 5 | 7.1 | 6.2 |
| `/api/v1/documents/` | 6 | 4 | 4.3 | 4.4 |
| `/api/v1/conversations/` | 3 | 3 | 3.8 | 3.1 |
| `/api/v1/collections/` | 6 | 3 | 7.4 | 4.5 |
| `/c/<id>/` | 26 | 14 | 25.5 | 14.3 |
| preview (1-page doc) | 5 | 5 | 6.7 | 4.2 |

Highlights: `cs299` preview 1.11s (extract) → 0.03s (cached); ask breakdown
measured (embed 821 ms / search 8 ms / LLM 1752 ms); `cs299` ingestion now
completes in one run with token-budgeted batches + resume.
