# Money Coach: Architecture Design

**Phase 1 · v1.14 · 2026-12-24** · Built from [`PRD.md`](PRD.md) v1.14 using the `money-coach-architecture` skill. v1.1 applies a full PRD traceability audit; v1.2 applies the confirmed items of the pre-build gap review in `GAPS.md`; v1.3 adds reranking, self-correcting search and long-chat handling; v1.4 adds model routing, semantic caching and memory across chats; v1.5 applies the final pre-build review (section 17); v1.6 adds the Phase 2 scaling plan (section 12.5), with no change to Phase 1; v1.7 adds a circuit breaker with jitter (section 10.1), user feedback (section 10.5), Phase 2 backups (section 12.5) and patterns by name (section 12.6); v1.8 fixes the 5 medium gaps from the review of v1.7 (section 17); v1.9 adds paging and sort order to every growing list (PRD LR1–LR4, sections 5 and 8, section 17); v1.10 adds the endpoint changes from the independent UX review of 2026-12-21 (PRD section 7.5 and BR-T10, BR-L2, BR-G4, BR-V2, F16; sections 4, 5, 8 and 17). v1.11 adds two auth rules decided by the owner on 2026-12-23 (PRD BR-A7 disabled account, BR-A10 admins; sections 4, 8, 9, 11, 13 and 17). v1.12 adds the API side of the nine doc decisions settled the same day (PRD v1.13; sections 8, 10, 11, 13 and 17). v1.12 also applies a security re-check of every pinned version, done the same day (Node.js 26.15.1, safe minimum versions for indirect dependencies, section 3.4 and section 17). v1.13 moves PostgreSQL from 19.0 to 18.7 for Azure parity (ADR-0005 amendment) and matches the Kafka healthcheck to the code (section 17). v1.14 adds the eight decisions from the coverage check of 2026-12-24 (PRD v1.14; sections 1.2, 7, 9, 12, 12.3, 12.5, 13 and 17).

| | |
|---|---|
| Status | **FINAL: finalised by the owner, 2026-12-15. Verdict: GO.** All ADRs 0001–0012 accepted; the industry-standard gap review is closed (section 16); five audits applied (section 17). No open questions. Build (F1) not started. Later changes are recorded in the section they affect and in section 17; a new ADR file is written only if the owner asks for one (owner's rule, 2026-12-17) |
| Source of truth | `docs/PRD.md` v1.14 (2026-12-24). Where it differs from `D:\money-coach\docs\PLAN.md` v2 (2026-12-14), the PRD wins (section 15) |
| Evidence rule | Every version was read from its official registry on 2026-12-15 and re-checked the same day (section 3). Facts from docs carry a link. Anything not verified is marked **Unverified** with a check to run |
| Decisions | ADRs in [`docs/decisions/`](decisions/) |

---

## 1. Requirements summary

### 1.1 Functional (from PRD)
F1–F20, in brief:
- **Accounts and setup:** auth with refresh rotation and roles; onboarding; JSONB templates.
- **Money data:** manual entry with FX conversion; cursor-paginated transactions; CSV import through **storage → outbox → Kafka → worker**; background export.
- **Insights:** cached dashboard + "Explain my month"; budgets with once-only alerts.
- **AI:** RAG with hybrid search; a LangGraph multi-agent coach with streaming; an internal MCP server; guardrails; evals.
- **Operations:** admin console; seeder + "Load sample data"; logging, tracing and usage tracking; CI; forgot password (P1).

### 1.2 Non-functional targets (PRD section 12)
| Area | Target |
|---|---|
| Latency (local, seeded) | CRUD/list p95 < 300 ms; cached dashboard p95 < 150 ms; coach first token < 3 s |
| Import throughput | 1,000 rows < 30 s in fake-LLM mode |
| Page load | Main content (LCP) ≤ 2.5 s on the built app, measured once in M5 (section 9) |
| Reliability | No lost events (outbox); idempotent consumers; 3 retries with jitter then DLQ; circuit breaker on Gemini and Frankfurter; LLM failure never blocks non-AI features |
| Scalability readiness | Stateless API (JWT + Redis) so copies can be added in Phase 2 |
| Security | OWASP LLM Top 10 2025 items in PRD section 11; zero cross-user leaks |
| Accessibility / browsers | Labels on inputs, keyboard navigation, visible focus, colour not the only signal; usable at 375 px; latest Chrome and Edge (section 9) |
| Cost | ₹0 (local Docker + free tiers) |

### 1.3 Constraints
- Laptop: Ryzen 5 5500U, ~9.8 GB usable RAM; **Docker/WSL capped at 3 GB**; Docker data on D:.
- Gemini free tier: per-project limits that reset at midnight Pacific time ([rate limits](https://aistudio.google.com/docs/rate-limits)), possibly very low (PRD R2), so a shared LLM budget is required (MM7).
- Synthetic data only. Phase 1 has **no load balancer** (Phase 2).
- **About 88.5 h**: the PRD's 73.5 h, plus about 9.5 h from the accepted gap-review items (section 16), plus about 5.5 h from the database design (ADR-0011/0012). Hybrid build; the owner hand-writes the parts in PRD 15.2.

### 1.4 Assumptions
- A1: One developer, one machine; Phase 1 serves one demo user at a time plus tests.
- A2: The Frankfurter API stays free and keyless (PRD R5 handles outages).
- A3: Cloudflare R2 activates with no charge; otherwise local-folder storage is used (PRD R3).

---

## 2. Architecture overview

### 2.1 System context (C4 level 1)
```
 ┌──────────┐   HTTPS (dev: http://localhost:5173)   ┌─────────────────────────────┐
 │ User /   │ ─────────────────────────────────────▶ │        Money Coach          │
 │ Admin    │ ◀───────── streamed answers ────────── │  (web app + API + workers)  │
 └──────────┘                                        └───┬──────────┬──────────┬───┘
                                                         │          │          │
                                       Gemini API ◀──────┘          │          └──────▶ Frankfurter API
                                  (chat + embeddings)               │                   (ECB FX rates)
                                                                    ▼
                                              Cloudflare R2 (files) · LangSmith (LLM traces)
```

### 2.2 Containers (C4 level 2, Docker Compose)
```
 Browser
   │  Vite dev server :5173  (React SPA on the host; proxies /api → http://localhost:8000, the api's published port, so the browser sees one origin)
   ▼
 ┌──────────────── docker network "app" (normal bridge network) ────────────────────────┐
 │                                                                                       │
 │  api  (FastAPI, uvicorn)  :8000 ── published to host                                  │
 │   • modules: auth, users, templates, transactions, fx, imports, exports, dashboard,   │
 │     budgets, notifications, rag, coach, guardrails, admin, usage, evals, seed         │
 │   • writes data + outbox row in ONE transaction                                       │
 │   • coach: LangGraph agents ── MCP client (streamable HTTP + 5-min Ed25519 JWT) ──┐   │
 │                                                                                    │   │
 │  mcp  (MCP server, Starlette app)  :8100 ── NOT published  ◀──────────────────────┘   │
 │   • tools: get_spending_summary, get_category_spend, search_transactions,             │
 │     get_budgets, propose_budget, propose_memory, search_docs (set_budget: click only) │
 │                                                                                       │
 │  worker  (same image, different command)                                              │
 │   • outbox relay (one instance, advisory lock; no row locks during produce) → Kafka   │
 │   • consumers: import, recategorise, export, budget-alerts, doc-ingest, merchant-embed│
 │   • schedulers: rate_pending retry (15 min), clean-ups (section 6)                    │
 │                                                                                       │
 │  postgres 18 + pgvector 1.0   redis 8.12   kafka 4.4 (native, KRaft)                  │
 │  jaeger 2.23 (OTLP/HTTP :4318 in; UI :16686 published) ◀── traces from api/worker/mcp  │
 └───────────────────────────────────────────────────────────────────────────────────────┘
   External: Gemini API · Frankfurter · Cloudflare R2 (or ./data/storage locally) · LangSmith
```
- **Network:** a normal bridge network, **not** Compose `internal: true`, because api, worker and mcp must reach Gemini, Frankfurter and R2. The MCP server is isolated by having **no published port** plus the signed user-context JWT (ADR-0008).

### 2.3 Architecture style: modular monolith + worker + internal tool server
- **One codebase, three processes** (`api`, `worker`, `mcp`) sharing the same modules. Modules own their tables and talk only through service functions (router → service → repository) (ADR-0001).
- **Why not microservices:** one developer, one database, a 3 GB RAM limit, and no need for independent scaling or deploys yet. The first candidate to split later would be `imports` (CPU and LLM heavy, already behind Kafka).
- **Why MCP is a separate process:** BR-M2 requires the tool server to trust only a signed user context and be unreachable from outside. A container with no published port, holding only a public key, enforces that.

---

## 3. Technology baseline (verified and re-checked 2026-12-15)

Every version below was read from the official registry on 2026-12-15 (PyPI JSON API, npm registry, nodejs.org `dist/index.json`, Docker Hub tags API, endoflife.date). It was re-checked the same day with no changes. Exact versions are pinned in lock files (`uv.lock`, `package-lock.json`); re-check before each milestone.

### 3.1 Runtimes and infrastructure
| Component | Version | Evidence / note |
|---|---|---|
| Python | **3.14.11** (`python:3.14.11-slim`) | ADR-0005. Supported to 2030-10. Chosen over 3.15.3 because onnxruntime 1.32.0 has no 3.15 wheel and presidio-analyzer requires < 3.15. All 22 compiled dependencies checked have 3.14 Linux wheels |
| uv | 0.13.15 | PyPI |
| Node.js | **26.15.1 LTS** ("Lithium"; 26.15.0 and older have the critical `JSON.parse` bug CVE-2026-143945, section 3.4) | Satisfies react-router ≥ 22.22, Vite ≥ 22.12, Vitest ≥ 26, ESLint ≥ 24 |
| PostgreSQL + pgvector | **18.7 + 1.0.0** (`pgvector/pgvector:1.0.0-pg18`) | ADR-0005, amended 2026-12-23 (was 19.0): Azure Flexible Server documents 18, not 19, so laptop, CI and Azure match |
| Redis | **8.12.2** (`redis:8.12.2-alpine`) | endoflife.date + Docker Hub |
| Kafka | **4.4.0** (`apache/kafka-native:4.4.0`, KRaft combined mode) | Apache describes the native image as "well-suited for non-production development and testing", which matches Phase 1 |
| Tracing backend | **Jaeger 2.23.0** (`jaegertracing/jaeger:2.23.0`, in-memory) | ADR-0006 |

### 3.2 Backend (Python)
| Purpose | Package | Version | Note |
|---|---|---|---|
| Web framework | fastapi | 0.168.1 | Built-in `EventSourceResponse` since 0.135.0 ([docs](https://fastapi.tiangolo.com/tutorial/server-sent-events/)) |
| ASGI server | uvicorn (+ uvloop 0.24.0, httptools) | 0.57.0 | |
| Validation / settings | pydantic / pydantic-settings | 2.14.4 / 2.16.4 | |
| ORM / migrations | sqlalchemy / alembic | 2.1.10 / 1.20.1 | |
| Postgres driver | psycopg[binary,pool] | 3.3.10 / pool 3.3.4 | ADR-0003: one driver (`postgresql+psycopg://`) for the app and LangGraph memory |
| pgvector types | pgvector (python) | 0.5.1 | |
| Redis client | redis (`redis.asyncio`) | 8.2.1 | |
| Kafka client | aiokafka | 0.15.0 | ADR-0004, day-1 Kafka 4.4 smoke test. A fallback must keep per-message headers (section 6) |
| JWT | pyjwt[crypto] | 2.15.1 | EdDSA (Ed25519) ([PyJWT](https://pyjwt.readthedocs.io/en/stable/algorithms.html)); one key per token type (ADR-0008) |
| Password hashing | pwdlib[argon2] | 0.4.2 | `PasswordHash.recommended()` = Argon2 ([FastAPI tutorial](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)) |
| HTTP client | httpx | 0.29.0 | Frankfurter; also the ASGI test client |
| Object storage | aioboto3 | 15.5.0 | R2 endpoint `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`, `region_name="auto"` ([Cloudflare](https://developers.cloudflare.com/r2/examples/aws/boto3/)). `endpoint_url` through aioboto3 is **Unverified**; check it in the F7 storage spike |
| Uploads | python-multipart | 0.0.34 | |
| Logging | structlog | 26.1.0 | JSON with `trace_id`/`span_id`; a redaction processor drops password, token, cookie and authorization fields. The SQLAlchemy engine runs with `hide_parameters=True`; otherwise its error text contains the row's values ([source](https://github.com/sqlalchemy/sqlalchemy/blob/rel_2_1_10/lib/sqlalchemy/exc.py)) |
| Tracing | opentelemetry-api / -sdk / -exporter-otlp-proto-http | 1.46.1 | ADR-0006 |
| Auto-instrumentation | opentelemetry-instrumentation-fastapi, -psycopg, -redis, -httpx, -aiokafka | 0.67b1 | The project labels these beta. Async psycopg coverage is **Unverified**, so check spans in F1 |
| LLM framework | langchain / langchain-core | 1.7.0 / 1.9.5 | |
| Agents | langgraph | 1.3.3 | |
| Agent memory | langgraph-checkpoint-postgres | 3.3.0 | `AsyncPostgresSaver`; own connections need `autocommit=True`, `row_factory=dict_row` |
| Gemini | langchain-google-genai (+ google-genai 3.9.0) | 4.6.0 | Embeddings support `output_dimensionality` and `task_type` ([docs](https://docs.langchain.com/oss/python/integrations/text_embedding/google_generative_ai)). `gemini-embedding-001` by name is **Unverified** there, so confirm it in the F11 spike |
| Reranker (CPU, no PyTorch) | fastembed | 0.10.0 | Read from PyPI 2026-12-17. Cross-encoder `Xenova/ms-marco-MiniLM-L-6-v2` (Apache-2.0, ~80 MB, [source](https://github.com/qdrant/fastembed/blob/main/fastembed/rerank/cross_encoder/onnx_text_cross_encoder.py)). It needs `onnxruntime` (1.32.0 has a Python 3.14 wheel) and `tokenizers` < 1.0. Chosen over FlashRank, whose last release is from 2025-01-06 |
| LLM tracing / evals | langsmith | 0.16.12 | Datasets + experiments (section 10.5) |
| MCP server | mcp | 2.3.0 | v2 stable; `streamable_http_app()` ([docs](https://py.sdk.modelcontextprotocol.io/run/asgi/)) |
| MCP client for LangGraph | `langchain[mcp]` extra | with langchain 1.7.0 | `langchain-mcp-adapters` is archived and points here; what the extra installs is **Unverified**, so check at F13 |
| Tests | pytest / pytest-asyncio | 9.2.0 / 1.5.0 | |
| Lint / types | ruff / mypy | 0.17.7 / 2.4.1 | |
| Dependency audit | pip-audit | 2.10.1 | ADR-0009 |

### 3.3 Frontend (npm `latest` tags, peer dependencies checked)
| Purpose | Package | Version | Note |
|---|---|---|---|
| UI | react / react-dom | 19.3.1 | |
| Language | typescript | **6.0.3** | ADR-0005: typescript-eslint 8.76.0 requires `typescript <6.1.0` |
| Build | vite / @vitejs/plugin-react | 8.4.3 / 6.3.1 | |
| CSS | tailwindcss / @tailwindcss/vite | 4.3.5 | |
| State | @reduxjs/toolkit / react-redux | 2.16.0 / 9.3.1 | |
| API codegen | @rtk-query/codegen-openapi | 2.2.0 | From FastAPI `/openapi.json` |
| Routing | react-router | 8.5.4 | |
| Forms | react-hook-form / zod / @hookform/resolvers | 7.93.0 / 4.6.7 / 7.0.20 | |
| Charts | recharts | 3.11.3 | |
| Markdown | react-markdown | 10.1.0 | No raw-HTML plugin; `img` overridden to block remote images |
| Tests | vitest / @testing-library/react / msw | 5.1.2 / 16.3.3 / 3.0.11 | |
| Lint | eslint / typescript-eslint | 10.17.0 / 8.76.0 | |

### 3.4 Security re-check (2026-12-23)
Every pinned version was checked against its official security page and the OSV and GitHub advisory databases (sources in section 17). Result: **no known open vulnerability at any pin after the Node.js change below.**
- **Node.js 26.15.1** (was 26.15.0). 26.x up to 26.15.0 has a critical memory-corruption bug in `JSON.parse()` with a reproduced remote-code exploit, fixed in 26.15.1 on 2026-12-17 ([advisory](https://nodejs.org/en/blog/vulnerability/december-2026-json-parse-vulnerability)). Node.js 25 is end-of-life (2026-03-31) and is never used. Node.js 24.24.0 is a safe alternative (not affected, and every frontend package allows it), but 26 stays, so CI and the tooling need no change. Node runs only on the laptop and in CI; the built app is static files.
- **Python 3.14.11** is the newest 3.14 release. Two medium CPython issues have no released fix yet: duplicate `Content-Length` in `http.client` (CVE-2026-147483; httpx has its own parser) and `ssl.get_server_certificate` not checking identity (CVE-2026-19552; our code doesn't call it). Move to 3.14.12 when it is released.
- **Containers:** PostgreSQL 19.0 (`pgvector/pgvector:1.0.0-pg19`, built 2026-12-08, after the November fixes, with pgvector rebuilt; replaced by 18.7 on 2026-12-23, ADR-0005 amendment, whose image `1.0.0-pg18` reports PostgreSQL 18.7), Redis 8.12.2, Kafka 4.4.0 and Jaeger 2.23.0 are each the latest of their line with no open CVE. If nginx is added, use 1.30.9 or newer.
- **Safe minimum versions** for packages we don't pin directly. The lock files must resolve at least: `h11` 0.16.0, `aiohttp` 3.14.4, `requests` 2.33.0, `urllib3` 2.8.0, `Pillow` 13.0.0 (via fastembed; 13.0.0 still has one moderate `ImageMath` bug, GHSA-rr9w-vmjp-9cg9, with no fix yet; text embedding doesn't use `ImageMath`) and `mdast-util-to-hast` 13.2.1 (via react-markdown). `orjson` must not appear in the lock (it has unfixed CVEs; nothing we pin needs it). Enforced as constraints in `pyproject.toml` and `overrides` in `package.json`, then checked by pip-audit and npm audit after the first install (ADR-0009).
- **Vite dev server:** never start it with `--host` or `server.host`. The December Vite remote-code bug (CVE-2026-140097) needed a dev server open to the network; 8.4.3 is not affected, and the rule keeps the next one out.
- **Laptop (outside the repo):** Node.js 26.15.1, Docker Desktop 4.103.0 (bundles Docker Engine 29.10.2 with 12 CVE fixes; installed 4.101.0), uv 0.13.15 (installed 0.13.10). Git 2.56.1 is already patched.

---

## 4. Backend structure

```
backend/
  pyproject.toml  uv.lock  alembic.ini  tasks.py (the `task` script: `uv run task keys | eval | eval-live`,
             run from backend/; replaces a Makefile, which Windows lacks)
  app/
    core/      settings.py (incl. SUPPORTED_CURRENCIES: INR, USD, EUR, GBP, SGD, AUD, CAD, JPY; no AED;
               optional SUPPORT_EMAIL, shown on the disabled-account and error pages, PRD SR4)
               db.py  redis.py  security.py (Ed25519 JWTs per token type, pwdlib)  deps.py (get_current_user,
               require_user (409 until onboarding is done), require_admin)  errors.py (RFC 9457)  logging.py (structlog + trace_id + redaction)
               telemetry.py (OpenTelemetry)  ratelimit.py  idempotency.py
    llm/       gateway.py (the only door to Gemini: modes, global cap + priority, quotas, masking, retries,
               usage record)  embeddings.py  prompts/ (versioned)
    events/    bus.py (EventBus interface)  kafka.py  outbox.py (write helper)  cloudevents.py (ce_ headers)
               schemas/ (one Pydantic model per event type → JSON Schema in /schemas)
    storage/   base.py (Storage interface)  r2.py (pre-signed URLs)  local.py (HMAC-signed /files links)
    modules/   auth/ users/ templates/ transactions/ fx/ imports/ exports/ dashboard/ budgets/
               notifications/ rag/ coach/ guardrails/ admin/ usage/ evals/ seed/ (personas + fixtures)
                 └─ each: router.py  service.py  repository.py  schemas.py  models.py  (sql/ for raw SQL)
    cli.py     create-admin (BR-A9), seed (users → templates/personas → knowledge docs, by milestone)
    main.py
  worker/      main.py  relay.py  consumers/*.py  schedulers.py
  mcp_server/  main.py (Starlette app from mcp)  tools.py  context.py (verify Ed25519 user-context JWT)
  migrations/
  tests/       unit/  api/  contract/ (ADR-0007)  integration/
schemas/       event JSON Schemas (generated, committed)
evals/         golden.yaml  retrieval.yaml  categorisation/ (seeded rows with true categories)
               recordings/  baselines/retrieval.json  run.py
keys/          Ed25519 key pairs (git-ignored; made by `uv run task keys`)
frontend/      (section 9)
docker-compose.yml  Dockerfile (multi-stage)  .env.example  .gitignore  .dockerignore
```

**Rules:**
- Routers never touch SQL.
- Services hold the business rules, with the PRD's BR codes cited in docstrings.
- Repositories hold SQL: the ORM for CRUD, and raw SQL files for hybrid search and dashboard totals, so `EXPLAIN` can tune them.
- Cross-module calls go through services only.
- `core/deps.py` provides `require_user` (money endpoints refuse the admin role, which has no money data) and `require_admin` (admin routes). Both run `get_current_user`, which answers 403 `account-disabled` for a disabled user (PRD BR-A7). Auth endpoints, including `POST /auth/password`, serve both roles.

---

## 5. Data model (PostgreSQL)

> **The full physical design** (DDL, schemas `auth` / `money` / `ai` / `ops`, RLS policies, roles, indexes, queries) is in [`DB_DESIGN.md`](DB_DESIGN.md) (ADR-0011, ADR-0012). That document governs where the two differ. The table below is the logical summary.

**Conventions:**
- Primary keys: `uuid DEFAULT uuidv7()`. These are time-ordered and built into PostgreSQL since version 18 ([release notes](https://www.postgresql.org/docs/18/release-18.html)), so `(date, id)` is a stable cursor.
- Times and dates: `timestamptz` for system times; `DATE` for transaction dates (MM3).
- Money: `NUMERIC(14,2)`. Currency: `text` + `CHECK (~ '^[A-Z]{3}$')` ISO 4217 (`char(n)` is avoided: design-postgres-tables).
- Editable tables carry `row_version` for optimistic locking (`If-Match`; 412 or 404 as described in section 8; ADR-0012 D8).
- Ownership: every user-owned table has `user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE`. **Exceptions:** `llm_usage`, `audit_log`, `guardrail_events` and `dead_letters` use a nullable `user_id` with `ON DELETE SET NULL`, so they survive anonymised (BR-S3).
- Storage keys always start with `users/{user_id}/`, so one prefix delete removes a user's files.
- `created_at` on every table.

| Table | Key columns | Constraints and indexes | PRD |
|---|---|---|---|
| `users` | id, email, password_hash, role (`user`/`admin`), is_active, base_currency, display_currency, timezone (default `Asia/Kolkata`), onboarded_at, last_login_at | unique `lower(email)`; check role; index (created_at desc, id desc) for the admin list (LR3) | F2, F3 |
| `data_versions` | user_id (pk, → users cascade), **version bigint**, updated_at | the hot MM5 counter, kept out of the wide users row (DB_DESIGN choice B); fillfactor 90; created at sign-up | MM5 |
| `refresh_tokens` | id, user_id, family_id, token_hash, expires_at, used_at, revoked_at | unique token_hash; index (family_id), (user_id) | BR-A3, A4, A8 |
| `templates` | id, user_id (NULL = admin default), kind (`salaried`/`student`/`freelancer`/`custom`), name, **fields jsonb** (each field has a fixed `key` next to its editable label; DB_DESIGN §4.2), default_categories jsonb (defaults only), retired_at | partial unique (user_id) where user_id is not null | F4, BR-T1, T6 |
| `categories` | id, user_id, template_id, name, grp (`income`/`expenses`/`savings`/`system`), system_kind (`uncategorised`/`transfer`), sort_order, archived_at, merged_into_id | partial unique (user_id, lower(name)) where archived_at is null; system categories can't be archived. Listed in template order (LR4); no extra index, because a user has only a few dozen categories | BR-T3, T7–T10 |
| `transactions` | id, user_id, category_id, type (5 types, MM1), txn_date, description, merchant_key, original_amount, original_currency, fx_rate numeric(18,8), fx_rate_date, base_amount, status (`posted`/`rate_pending`), source (`manual`/`import`/`sample`), import_job_id, **fingerprint** (frozen for imported and sample rows; BR-C8), custom_fields jsonb, `description_tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple', coalesce(description, ''))) STORED` (two-argument form, which is immutable: [PostgreSQL docs](https://www.postgresql.org/docs/current/textsearch-tables.html)) | check original_amount > 0; check (status='posted') = (base_amount is not null); **index (user_id, txn_date desc, id desc)**; index (user_id, category_id, txn_date); index (user_id, fingerprint); index (user_id, merchant_key); no GIN on description_tsv (RLS prevents its use, DB_DESIGN choice D); partial (user_id) where status='rate_pending' | F5–F7, MM1–MM6 |
| `deleted_fingerprints` | user_id, fingerprint, deleted_at | pk (user_id, fingerprint) | BR-I4b |
| `user_rules` | id, user_id, merchant_key, category_id | unique (user_id, merchant_key) | BR-L3 |
| `merchant_category_cache` | user_id, merchant_key, category_id | pk (user_id, merchant_key) | BR-I6 |
| `fx_rates` | base, quote, rate_date, rate numeric(18,8), fetched_at | pk (base, quote, rate_date): the lookup is "this pair, latest date ≤ the transaction date" | BR-C2, C3, C5 |
| `import_jobs` | id, user_id, file_name, file_sha256, storage_key, status, imported / matched_existing / previously_deleted / error counts, error_report_key, failure_reason, **trace_id**, started_at, finished_at, file_purged_at | **partial unique (user_id, file_sha256) where status <> 'failed'**: the database itself blocks a second upload of the same file while one is queued, processing or completed, even if two requests race; a failed file can be uploaded again; index (user_id, created_at desc, id desc) for the history (LR3) | BR-I3, I11, I13 |
| `export_jobs` | id, user_id, date_from, date_to, status, storage_key, expires_at, failure_reason, finished_at | index (user_id, created_at desc, id desc) (LR3) | F8 |
| `outbox` | id bigint identity, topic, msg_key, payload jsonb, headers jsonb (ce_ attributes + traceparent), published_at | partial index (id) where published_at is null | MM5a |
| `processed_messages` | consumer_group, message_id, processed_at | pk (consumer_group, message_id) | BR-I9 |
| `dead_letters` | id, topic, **consumer_group**, msg_key, user_id (nullable, `ON DELETE SET NULL`), job_id, ce_type, reason, attempts | index (created_at desc, id desc) (LR3) | BR-I9, BR-S4, F16, S19 |
| `budgets` | id, user_id, category_id, amount (NULL = removed from this month), effective_from (1st of month) | unique (user_id, category_id, effective_from) | BR-B1 |
| `alerts` | id, user_id, category_id, category_name_snapshot, month, threshold (80/100), spend_at_fire, budget_at_fire | **unique (user_id, category_id, month, threshold)** | BR-B4, B5 |
| `notifications` | id, user_id, kind, payload jsonb, read_at | index (user_id, created_at desc, id desc) (LR3); partial (user_id) where read_at is null | BR-B6 |
| `chat_threads` | id, user_id, title, created_at, **updated_at** | index (user_id, updated_at desc, id desc) where not deleted (LR3). Delete = soft delete (`deleted_at`); a job removes the row, messages and LangGraph checkpoints 5 minutes later, after any running reply (hard 120 s deadline) has ended (DB_DESIGN choice E) | BR-G4 |
| `chat_messages` | id, user_id, thread_id (composite FK `(user_id, thread_id) REFERENCES chat_threads (user_id, id) ON DELETE CASCADE`), role, content, sources jsonb | index (user_id, thread_id, id): ordered by the uuidv7 `id`, because `created_at = now()` ties inside one transaction | BR-G4, S11 |
| `user_memories` | id, user_id, content (≤ 200 characters), created_at | unique (user_id, lower(content)); at most 20 per user (service rule), so the list is not paged and is sorted in memory, newest first; deleted with the user | BR-G11 |
| LangGraph checkpoint tables | created by `AsyncPostgresSaver.setup()`; `thread_id` = chat_threads.id | no foreign key, so the `mc_jobs` clean-up removes them 5 minutes after a thread or account is deleted (DB_DESIGN choice E) | BR-G4, S2 |
| `knowledge_docs` / `doc_chunks` | doc: id, slug, title, version, source_key (where the text lives), content_sha256, failure_reason, status of the latest upload (`indexing`/`ready`/`failed`; search doesn't filter on it, because chunks are swapped in one transaction); chunk: id, doc_id, section, content, **embedding vector(768)**, `tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(section, '') || ' ' || content)) STORED` | **HNSW (embedding vector_cosine_ops)**; GIN (tsv); cascade on doc | F11, S17 |
| `merchant_embeddings` | user_id, merchant_key, embedding vector(768), model | pk (user_id, merchant_key); **no vector index**: exact per-user search through the primary key, because a global HNSW index is filtered by RLS only after the scan (DB_DESIGN choice C) | BR-R4 |
| `guardrail_events` | id, user_id (nullable, `ON DELETE SET NULL`), stage (`input`/`output`), reason_code | index (created_at) | BR-SG5, S18 |
| `eval_runs` | id, mode (`recorded`/`live`), model_id, prompt_version, git_sha, scores jsonb (one entry per metric: `{metric: {value, threshold, passed}}`, PRD BR-V2), passed, **experiment_url** | index (created_at desc, id desc) (LR3) | BR-V2 |
| `llm_usage` | id, user_id (nullable, `ON DELETE SET NULL`), purpose (`categorise`/`explain`/`chat`/`embed`/`judge`), model, model_family (`chat`/`embed`), tokens_in, tokens_out, latency_ms, est_cost, status | index (created_at); (user_id, created_at) | F18, BR-S3 |
| `audit_log` | id, actor_user_id (nullable, `ON DELETE SET NULL`), action, target_type, target_id (cleared when the target user is deleted), details jsonb (never content) | index (created_at) | BR-AD2 |
| `deleted_users` | user_id, deleted_at, pending_thread_ids uuid[], cleanup_done_at | pk (user_id); mirrored in a Redis set | BR-S2, S4 |

**Write rule (MM5 + MM5a):** every money-data write runs in one transaction, in this order:
1. The data change.
2. `INSERT INTO outbox (transactions.changed …)`.
3. **Last**, `UPDATE data_versions SET version = version + 1 WHERE user_id = …`.

Bumping the version last keeps the version-row lock as short as possible: a 5,000-row import doesn't block that user's manual entries for the whole job. Either everything commits or nothing does.

**Budget and category writes (cache-aside invalidation, [Microsoft pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/cache-aside)):** budget create, change or remove (`PUT /budgets`, and the coach's confirmed `set_budget`) and category rename or archive also bump the data version, so the cached dashboard (budget bars, names) and "Explain my month" refresh. Budget writes also emit `transactions.changed` with `source = 'budget'` and pairs = (that category, current month), so `budget-alerts` rechecks spend against the new amount.

**Time-zone change (BR-S5):** `PATCH /me` with a new `timezone` follows the same rule. It emits `transactions.changed` with `source = 'timezone'` and pairs = every budgeted category × the old and the new "current month", then bumps the version.

**"Only while no transactions exist" checks** (sample data, F17): the request starts with `SELECT … FROM data_versions WHERE user_id = :uid FOR UPDATE` (DB_DESIGN §8), then re-checks that the user has no transactions. Two clicks can't both insert. **Base currency** is set only in `POST /me/onboarding` (a first-time step, before any transaction) and cannot be changed through `PATCH /me`, so it can't race the first transaction (BR-S1; S14 has no base-currency control).

**Vectors:** embeddings are normalised before insert and queried with cosine distance. pgvector 1.0 turns on iterative HNSW scans by default, so filtered vector search keeps returning enough rows (re-confirm in the pgvector 1.0 notes during F11).

---

## 6. Events (Kafka)

| Topic (`ce_type` = `moneycoach.<topic>.v1`) | Kafka key | Producer | Consumer group(s) | Data (CloudEvents binary mode) |
|---|---|---|---|---|
| `transactions.import_requested` | user_id | api (outbox) | `import-worker` | import_job_id |
| `transactions.recategorise_requested` | user_id | api (outbox) | `import-worker` | import_job_id |
| `transactions.changed` | user_id | api / worker (outbox) | `budget-alerts`, `merchant-embed` | source, import_job_id?, pairs [(category_id, month)] old + new |
| `exports.requested` | user_id | api (outbox) | `export-worker` | export_job_id |
| `documents.uploaded` | doc_id | api (outbox) | `doc-ingest` | doc_id, version |
| `<topic>.dlq` | same | consumers | none: each dead-lettered message is also written to the `dead_letters` table, which the admin "Failed jobs" page reads | original message + error + attempts |

- **Contract (ADR-0007):** CloudEvents `specversion 1.0`, Kafka **binary mode**.
  - **Value:** the event data as JSON.
  - **Headers:** `ce_id` (outbox ID), `ce_source`, `ce_type`, `ce_time`, `ce_subject`, `ce_dataschema`, plus W3C `traceparent` (ADR-0006). `traceparent` is saved in `outbox.headers` at write time, because the relay runs later in another process.
  - **Key** = the aggregate ID: user_id for user events, doc_id for knowledge documents. `ce_subject` follows the key.
  - **Evolution:** compatible changes keep the type; breaking changes add `.v2`, and both are published until every consumer has moved.
- **No usage event:** LLM usage is written directly by the LLM gateway for every purpose (one writer; section 10.1). The earlier `chat.completed` topic was removed to avoid double counting.
- **Partitions:** 3 per topic, replication factor 1 (single local broker). Keying by user keeps each user's events in order. `*.dlq` topics have `retention.ms` = 5 days and `segment.ms` = 1 day. Kafka deletes whole segments ("always done a file at a time"), so the worst case is about 6 days plus the broker's retention-check interval, safely under 7 days (BR-S4; [topic configs](https://kafka.apache.org/44/configuration/topic-configs/)).
- **Relay:** **one relay instance** (guarded by a Postgres advisory lock, which it keeps trying to get and takes again after a reconnect) runs in the worker. It runs as `mc_app` on a dedicated connection. Every 1–2 s it reads `SELECT … FROM outbox WHERE published_at IS NULL ORDER BY id LIMIT 100` with no row locks, produces each row with its headers in that order, then sets `published_at` for those IDs in one short transaction (no transaction stays open during the Kafka call; DB_DESIGN §7). Delivery is at-least-once.
  - **Ordering:** a single relay plus the user-ID Kafka key keeps each user's events in order, as the outbox pattern requires ("Messages must be sent to the message broker in the order they were sent", [microservices.io](https://microservices.io/patterns/data/transactional-outbox.html)).
  - **Edge case:** because concurrent transactions can commit slightly out of ID order, consumers are also built to be **order-insensitive**. They act on IDs and recompute from the current database state (spend, job status), so a late or repeated event changes nothing wrong.
- **Start-up and offsets (no event may be skipped):**
  - The worker creates all topics first, then starts the consumers, then the relay. Kafka's data is on a named Docker volume, so topics and offsets survive a restart.
  - Every consumer sets `auto_offset_reset="earliest"` and `enable_auto_commit=False`. aiokafka's defaults are `latest` and `True` ([source](https://github.com/aio-libs/aiokafka/blob/v0.15.0/aiokafka/consumer/consumer.py)): with `latest`, a consumer without a saved offset would silently skip events published before it joined.
  - Safety net: every 30 minutes a scheduler re-queues import and export jobs that have been `queued` for over 30 minutes, unless the outbox still has unpublished rows. A repeated event is harmless: the import consumer skips jobs in a final status, and the export consumer skips jobs that are `ready`, `expired` or `failed`.
- **Consumers:**
  - commit the offset manually, after processing;
  - dedupe through `processed_messages` or a natural unique key such as the alert key. **The `processed_messages` row is inserted in the same DB transaction as the consumer's writes**, so a crash can't leave work done but unrecorded. For `transactions.import_requested` only, the import consumer also skips a job that is already in a final status (`completed`, `completed_with_errors`, `failed`); re-categorisation always works on a finished job;
  - store only a fixed reason code (plus the SQLSTATE for a database error) in `dead_letters.reason` and `failure_reason`, never exception text, which could contain descriptions or amounts (BR-AD1). The same goes for logs and trace spans;
  - retry 3 times with exponential backoff and full jitter (a random delay up to the backoff, so retries don't arrive together; [AWS](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)), then send to the DLQ, write a `dead_letters` row (with the consumer group), and set the import or export job, or the knowledge document, to `failed` with a visible reason (BR-I9). **Only unfinished work is marked:** `WHERE status IN ('queued','processing')` for jobs, `'indexing'` for documents. A failed re-categorisation therefore leaves its completed import as it is; the rows stay Uncategorised and the user can run it again. If a malformed message has no readable job ID, the ID is taken from the original `ops.outbox` row, found by `ce_id`;
  - check the deleted-users tombstone first, **on every attempt** (BR-S4). If an account is deleted in the middle of an import, the commit fails on its foreign key, nothing is saved, and the next attempt sees the tombstone and drops the message.
- **Long imports:** aiokafka removes a consumer from its group after 5 minutes between polls (`max_poll_interval_ms`, default 300000, [source](https://github.com/aio-libs/aiokafka/blob/v0.15.0/aiokafka/consumer/consumer.py)), and the message is then delivered again. A large import with many LLM batches can take longer, so `import-worker` sets it to 15 minutes and stops LLM categorisation 10 minutes into a job; rows left over become Uncategorised (BR-I10). Both are starting values to measure in F7.
- **Embedding cap reached (MM7):** `merchant-embed` and `doc-ingest` treat "paused" as handled, not as an error: no retry and no dead letter. The embedding catch-up scheduler below finishes the work.
- **Client fallback (ADR-0004):** if aiokafka fails the smoke test, the replacement client must still send per-message headers (confluent-kafka's non-batched produce path), because binary mode and `traceparent` depend on headers.
- **Schedulers** (worker, one instance, guarded by a Postgres advisory lock):
  - rate_pending retry every 15 min
  - delete published outbox rows after 7 d
  - `processed_messages` after 7 d
  - `dead_letters` after 7 d
  - expired refresh tokens, daily
  - **embedding catch-up:** hourly; embeds merchants that have no embedding yet and re-queues documents still `indexing` after 1 hour (DB_DESIGN §6.2, §8)
  - **deleted-thread purge:** every minute, for threads deleted more than 5 minutes ago (DB_DESIGN choice E)
  - **deleted-account clean-up:** every 15 min, retries until `deleted_users.cleanup_done_at` is set ([retry pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/retry); each step is idempotent). The steps: LangGraph `adelete_thread()` for each pending thread (only once the account has been deleted for 5 minutes, so a running reply has ended), delete the storage prefix `users/{user_id}/`, delete Redis `dash:{uid}:*`, `explain:{uid}:*`, `idem:{uid}:*`, `quota:*:{uid}:*`, `user:active:{uid}`
  - uploaded files and their error reports after 30 d
  - export files after 24 h (job → `expired`)

---

## 7. Redis usage

| Purpose | Key pattern | TTL | PRD |
|---|---|---|---|
| Dashboard cache (cache-aside) | `dash:{user}:{month}:{data_version}:{display_currency}:{fx_max_rate_date}` | 1 h (safety net) | BR-D2, C5 |
| Explain my month | `explain:{user}:{month}:{data_version}` | 24 h | BR-D3 |
| Today's FX rate (repeat-call guard only; every fetched rate is also upserted into `fx_rates`) | `fx:today:{base}:{quote}` | until 00:00 UTC | BR-C3 |
| FX range covered (dashboard; also tells entries and imports that stored rates can be trusted, DB_DESIGN §7) | `fx:range:{base}:{quote}:{month}` | none for past months; until 00:00 UTC for the current month | BR-C5 |
| Active-user flag | `user:active:{user}` | 60 s, deleted on admin change | BR-A7 |
| Logout blacklist | `bl:refresh:{sha256(token)}`; `refresh_tokens.revoked_at` is the durable record | until token expiry | BR-A4 |
| Budget confirmation | `confirm:{sha256(token)}` → {user, thread, payload_hash}; written by `api`, read and deleted in one step (`GETDEL`) by `set_budget` | 10 min, deleted on use | BR-M3 |
| Password reset (P1) | `reset:{sha256(token)}` → user | 15 min, deleted on use | F20 |
| Idempotency keys | `idem:{user}:{key}` → stored response | 24 h | API conventions |
| Rate limits | `rl:{scope}:{id}:{window}`; scopes: `login` (email + IP), `login_ip`, `signup`, `forgot_email`, `forgot_ip`, `api` | window length | BR-A5, F20, section 11 |
| Per-user daily quotas | `quota:{kind}:{user}:{yyyymmdd}` (coach, explain, imports, exports, llm_rows), in the user's time zone | until the user's midnight | MM7 |
| Global LLM cap | `llm:global:{mode}:{model}:{yyyymmdd}` (one counter each for the cheap chat, strong chat and embedding model, BR-G10; a separate counter per mode, so `fake` and `recorded` calls never use up the real quota), requests per day **in Pacific time**: Gemini limits are per model and per project, and daily quotas "reset at midnight Pacific time" ([rate limits](https://aistudio.google.com/docs/rate-limits)). Each model uses the same 70/80/90/100% tiers | 2 days | MM7 |
| Semantic cache (guide questions only) | vector set `semcache:{mode}:{version}` (a separate one per LLM mode, so `fake` answers never mix with real ones), where `version` is a hash of every guide's ID, version and status + the prompt version + the two model names. Each element is a question's vector, with the answer and sources as its attributes; at most 500 elements | 24 h from the set's creation | BR-R9 |
| One reply per chat | `coach:busy:{thread}` → random owner value, set only if absent | 150 s; after the reply is saved, deleted only if it still holds the owner's value, in one atomic step (a small Lua script) | BR-G3 |
| Circuit breaker (section 10.1) | `cb:{service}:fails` (failures in the current 60 s window), `cb:{service}:open` (calls fail at once), `cb:{service}:tripped` (the breaker opened recently, so the next call is a test), `cb:{service}:probe` (set only if absent: the one test call); `service` = `gemini:{model}` or `frankfurter` | 60 s / 30 s / 10 min, deleted on success / longer than one call's timeout | NFR reliability |
| Deleted users | set `tombstone:users` | none | BR-S4 |

Postgres is the source of truth; losing Redis loses only caches and counters.

---

## 8. API (FastAPI, `/api/v1`)

**Conventions:**
- **Errors:** RFC 9457 (`application/problem+json`, with `request_id` = trace ID).
- **Lists:** cursor pagination with a "Load more" button (PRD BR-L1, LR1–LR4):
  - **Request and answer:** `?cursor=` is opaque (base64 of the sort key + `id`). The answer is `{items, next_cursor}`; `next_cursor` is `null` on the last page, and the screen then hides the button.
  - **Page size:** 50 for `GET /transactions`, 20 for every other paged list.
  - **Order:** newest first with `id` as the tie-breaker (`id` is a time-ordered UUIDv7, section 5), so a row added between pages causes no duplicate or skip. Each list's sort key is in its endpoint below.
  - **Not paged:** `GET /me/memories` returns every note at once, newest first, because a user holds at most 20. `GET /admin/templates` and `GET /admin/docs` return every row, A to Z ignoring case (`lower(name)` / `lower(title)`, then `id`), because both lists are small and only the admin adds to them (PRD LR1). Category lists (`GET /template`, budgets) return every category in template order (LR4): system categories first, then Income, Expenses, Savings, each by `sort_order`, then `id`.
- **Background jobs:** 202 Accepted for queued work, with an `Idempotency-Key` header on job-creating POSTs.
- **Limits:** 429 with `Retry-After`.
- **Busy database:** a lock timeout (`55P03`) or deadlock (`40P01`) is retried once, then answered with 503 "busy, try again", never 500.
- **Other users' data:** 404, not 403.
- **Disabled account (PRD BR-A7):** 403 with problem type `account-disabled`. `POST /auth/login` returns it only after the password matches, so a wrong email or password keeps the one generic answer (BR-A5). `get_current_user` and `POST /auth/refresh` return it for a disabled user. The client tells it apart from a role 403 by the problem type and shows the disabled-account page (S20).
- **Edits (optimistic locking, ADR-0012 D8):**
  - **Version:** every editable row carries `row_version` in its JSON, in lists too, so no extra "get one" call is needed. The list rows also carry every field the edit form shows (DB_DESIGN §7). The client sends the version back as `If-Match: "<row_version>"`. `GET /me` and `GET /template` also return it as an `ETag` header.
  - **Where:** `PATCH`/`PUT`/`DELETE` on `/me` (PATCH only), `/template`, `/categories/{id}`, `/transactions/{id}`, `/coach/threads/{id}` (PATCH only), `/admin/templates/{id}` and `/admin/docs/{id}`. Deleting a thread or an account, and `POST` actions (archive, merge, retire, enable, disable), don't need it.
  - **Answers:** header missing → **428** ([RFC 6585 §3](https://www.rfc-editor.org/rfc/rfc6585#section-3)); row not visible to this user or gone → **404**; row changed since → **412** ([RFC 9110 §15.5.13](https://www.rfc-editor.org/rfc/rfc9110#section-15.5.13)), and the screen reloads the row.
  - **Bulk:** `POST /transactions/bulk` sends `{id, row_version}` per row. If any row changed, nothing is saved and the answer is 409 with the changed IDs, so a bulk action stays all-or-nothing (BR-L4).

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/signup` · `POST /auth/login` · `POST /auth/refresh` (cookie + custom header) · `POST /auth/logout` · `POST /auth/password` (both roles; admins call it from the admin account menu, PRD BR-A10) · P1: `POST /auth/forgot`, `POST /auth/reset` |
| Me / settings | `GET/PATCH /me` (display currency, time zone; **not** base currency; `GET /me` also returns `has_transactions`, true once any row exists, pending rows included, so the dashboard knows when to offer Load sample data, PRD BR-D5) · `POST /me/onboarding` (409 if `onboarded_at` is already set, so it runs exactly once; RFC 9110 §15.5.10) · money endpoints return 409 `onboarding-required` until it is done (allowed before onboarding: `GET /me`, `GET /templates/defaults`, auth endpoints; `POST /me/onboarding` takes the base currency, display currency and template choice, blank or a default to copy, in one call) · `GET /me/quotas` (daily counters for S11, S8, S13) · **`POST /me/sample-data`** (409 if any transactions exist; 422 for a blank template, where the button is hidden) · `DELETE /me` (password) · `GET /me/memories` (all notes, newest first, not paged) · `POST /me/memories` (a note that already exists is returned as it is; otherwise 409 at 20 notes) · `DELETE /me/memories/{id}` |
| Templates | `GET /templates/defaults` (every default not retired, A to Z by `lower(name)` then `id`, PRD F3; each with its `kind`) · `POST /templates/copy` (**not built in Phase 1**: no screen calls it, and `POST /me/onboarding` already copies the one template a user may have, BR-T2) · `GET/PATCH /template` · `POST /categories` · `PATCH /categories/{id}` · **`DELETE /categories/{id}`** (409 if in use, offering archive or merge) · `POST /categories/{id}/archive` (ends the category's budget from the current month, PRD BR-T10) · `POST /categories/{id}/restore` (409 if the category was merged, or if an active category has the same name; PRD BR-T10) · `POST /categories/{id}/merge` |
| Transactions | `GET /transactions?cursor&filters` (filters include `source` = `manual`/`import`/`sample` and `import_job_id`, which uses `transactions_import_job_idx`, PRD BR-L2) · `POST /transactions` (409 `possible-duplicate`, retry with `?confirm_duplicate=true`) · `PATCH/DELETE /transactions/{id}` (`PATCH` gives the same `possible-duplicate` answer) · `POST /transactions/bulk` · `POST /rules` (replaces the merchant's existing rule) |
| FX | `GET /fx/preview?amount&currency&date` |
| Imports | `POST /imports` (multipart → 202; 409 "already imported" for a completed job with the same file hash, and 409 "already being imported" if a `queued` or `processing` job has the same hash) · `GET /imports?cursor` (by `created_at`, newest first) · `GET /imports/{id}` (also returns `uncategorised_count`, counted live) · `GET /imports/{id}/errors` · `POST /imports/{id}/recategorise` (**202**, background; the page then polls `GET /imports/{id}` every 3 s for up to 2 minutes and compares `uncategorised_count`) · `GET /imports/sample.csv` |
| Exports | `POST /exports` (202) · `GET /exports?cursor` (by `created_at`, newest first) · `POST /exports/{id}/link` |
| Files (local storage only) | `GET /files/{key}?exp&sig` (HMAC-signed, 15 min) |
| Dashboard | `GET /dashboard?month&display` · `POST /dashboard/explain?month` |
| Budgets / alerts | `GET/PUT /budgets?month` (`PUT` accepts only the user's current month, else 422; past months never change, BR-B1) · `GET /notifications?cursor` (by `created_at`, newest first; with `unread_count`) · `POST /notifications/read` (also called when an alert is clicked, PRD BR-B6) |
| Coach | `GET /coach/threads?cursor` (by `updated_at`, latest activity first) · `POST /coach/threads` · `PATCH/DELETE /coach/threads/{id}` · **`GET /coach/threads/{id}/messages?cursor`** (20 messages per load, newest first by `id`; the screen shows them oldest at the top, PRD LR2) · `POST /coach/threads/{id}/messages` (**text/event-stream**; the first message sets the thread title to its first 60 characters, cut at a word, PRD BR-G4; 422 above 2,000 characters; 409 `reply-in-progress`) · `POST /coach/threads/{id}/confirm` (body `{confirmation_token, budgets: [{category_id, amount}]}`, section 10.2) · `POST /coach/messages/{id}/feedback` (body `{score: 1 | 0}` → 204; 404 unless it is the user's own assistant message and `LLM_MODE=live`; BR-G12, section 10.5) |
| Admin | `GET /admin/users?cursor` (by `created_at`, newest sign-up first) · `GET /admin/users?email=` (exact match, case ignored, uses the unique `lower(email)` index; returns 0 or 1 row; PRD F16) · `POST /admin/users/{id}/disable` · `POST /admin/users/{id}/enable` · `GET /admin/templates` (all, A to Z by name) · `POST /admin/templates` · `PATCH /admin/templates/{id}` · `POST /admin/templates/{id}/retire` (permanent; no un-retire) · `GET /admin/docs` (all, A to Z by title) · `POST /admin/docs` · `PUT/DELETE /admin/docs/{id}` (P1 UI; `.md`/`.txt`, UTF-8, at most 1 MB else 413; title 1–120 characters; slug made from the title, 409 if taken; PRD F16) · `GET /admin/usage?cursor` (one row per **UTC** day, newest day first, PRD LR2a; incl. refusals, plus errors and limit-reached counts from `llm_usage.status` `error` and `capped`) · `GET /admin/evals?cursor` (by `created_at`, newest first) · `GET /admin/failed-jobs?cursor` (by `created_at`, newest first) · `?user_id=` or `?job_id=` (exact match; user ID uses `dead_letters_user_idx`, job ID scans at most 7 days of rows, so no new index; PRD F16) |
| Ops | `GET /health` · `GET /ready` (Postgres, Redis, Kafka, outbox backlog) |

**Streaming:** the server returns `EventSourceResponse` (FastAPI ≥ 0.135). The browser reads it with `fetch` + `ReadableStream`, sending the `Authorization` header (MM8). Event kinds:
- `token`: answer text, released one checked sentence at a time (section 10.2)
- `replace`: clears the bubble and shows the refusal instead, when a sentence fails the output check
- `sources`: citations
- `confirm`: the proposed budgets, their confirmation token and its expiry time, for the UI card only. The card isn't saved: after a page reload the user asks again
- `memory`: a note the coach offers to remember, for the "Remember this?" card. Only the user's click saves it, through `POST /me/memories`
- `error`
- `done`: carries the assistant message's ID and `feedback: true|false` (true only in `live` mode, when the 👍/👎 buttons are shown, BR-G12)

On client disconnect, the LangGraph run and the Gemini call are cancelled. What is saved, and when, is in DB_DESIGN §8 (coach messages).

---

## 9. Frontend structure

```
frontend/src/
  app/        store.ts  router.tsx  layout/  ProtectedRoute.tsx  AdminRoute.tsx
              ErrorBoundary.tsx  NotFound.tsx (404)  Forbidden.tsx (403)
  api/        baseApi.ts (fetchBaseQuery + re-auth: on 401 → one shared refresh call → retry). Across tabs the
              refresh runs under navigator.locks.request('refresh') (Web Locks API), and the new access token is shared
              through a BroadcastChannel, so two tabs never send the same refresh token. Rotation treats a second use
              as theft and revokes the family (Auth0 rotation docs)
              generated/ (RTK Query endpoints + types from /openapi.json)
  features/   auth/ (authSlice: access token in memory)  onboarding/  dashboard/  transactions/ (hand-written)
              imports/  exports/  budgets/  notifications/  coach/ (useChatStream: fetch reader)  templates/
              settings/  admin/
  components/ ui/  Markdown.tsx (react-markdown, no raw HTML, img disabled, link allow-list)
```
- **After login:** an admin (role in the access token) goes to `/admin/users` and never to onboarding (PRD BR-A10); a user goes to onboarding until `onboarded_at` is set, otherwise to the `return` page or the dashboard. A 403 `account-disabled` from any call, or from the shared refresh, sends the app to the disabled-account page (S20), not the session-ended page (PRD BR-A7).
- **Admin password:** the admin layout's account menu has "Change password", a dialog that calls `POST /auth/password` (PRD BR-A10).
- **Polling:** job cards poll with RTK Query `pollingInterval: 3000` while `queued`/`processing`; the bell polls every 30 s (MM8).
- **Fresh screens:** tag invalidation after writes (`Transactions`, `Dashboard`, `Budgets`, `Quotas`) refreshes the screens; server-side caches are versioned separately.
- **One origin in development:** the Vite dev proxy makes the API same-origin; the CORS allow-list stays configured for Phase 2.
- **Headers:** CSP, `X-Content-Type-Options` and `frame-ancestors 'none'` are set by the API and by the Vite dev-server headers.
- **Page speed** (PRD section 12): each page is a separate file, loaded when its route is opened (React Router lazy routes). Lighthouse runs once on the production build (`vite build` + `vite preview`), never on the dev server, whose numbers don't match what users get.
- **Accessibility and devices** (PRD section 12): labels on every input, keyboard navigation with visible focus, colour never the only signal, usable at 375 px, tested on the latest Chrome and Edge.

---

## 10. AI architecture

### 10.1 LLM gateway (the only door to Gemini, for api, worker and mcp)
The gateway runs these steps in order, **in every mode**. The mode only changes step 4, so masking, quotas and usage records can be tested in development and CI without calling Gemini:
1. **Global cap and priority** (MM7), counted per model per Pacific-time day (section 7). Each model's daily cap uses these thresholds:
   - background embeddings (documents, merchants) pause at **70%**
   - categorisation at **80%**
   - Explain my month at **90%**
   - the coach at **100%**

   **Query embeddings made for the coach count at coach priority**, so search keeps working while the coach works.
2. **Per-user quota.** Helper calls (question rewrite, chat summary) are stored with purpose `chat` and run at coach priority, but don't use up one of the user's 30 messages (BR-G9).
3. **PII masking** (BR-SG2).
4. **The call,** by mode:
   - `live` calls Gemini through the circuit breaker below, with a timeout and 3 retries with exponential backoff and full jitter
   - `fake` returns a canned reply
   - `recorded` looks up a reply by a hash of model + **masked** messages + params (a miss is an error)
5. **Usage record:** the gateway is the **single writer** of `llm_usage`, for every purpose. Calls that didn't reach Gemini are stored with `model` = `fake` or `recorded:<model>` and cost 0, so they can't be mistaken for real usage.
6. **LangSmith trace** (`live` only). Masking for tracing doesn't depend on this step: the LangSmith client is created with `anonymizer` = the BR-SG2 masking function, which langsmith applies to the inputs and outputs of **every** traced run, including the coach graph's state (section 10.5).

Caps and quotas are settings. Eval runs set them high enough not to interfere, and the quota tests set them low.

**Circuit breaker** (`live` mode only; the owner hand-writes it, about 40 lines in the gateway). It follows the Closed → Open → Half-Open pattern ([Microsoft](https://learn.microsoft.com/en-us/azure/architecture/patterns/circuit-breaker)):
- **One breaker per service:** `gemini:{model}` for each of the three models, and `frankfurter` for exchange rates. The state is in Redis (section 7), so api, worker and mcp share it.
- **Counts as a failure:** a timeout, a connection error or a 5xx answer, counted once per call after its retries. A 4xx answer, a 429 or a refused quota doesn't count: quotas already handle those. A call cancelled by our side (the user left, or the 120 s reply deadline) never counts, so closed tabs can't open the breaker.
- **Closed → Open:** 5 failures within 60 s set `cb:{service}:open` for 30 s **and** `cb:{service}:tripped` for 10 minutes, then delete `fails`. While `open` exists, calls fail at once, without waiting for timeouts.
- **Half-Open** = `open` is gone but `tripped` is still there. The `fails` counter isn't used for this, because it can expire before `open` does. The first call that gets `cb:{service}:probe` (set only if absent; its lifetime is longer than one call's timeout, so a slow test can't let a second one start) is the one test call. It is a **single attempt with no retries**. Every other call still fails at once.
- **Test result:** success deletes `tripped`, `fails` and `probe`, so the breaker is closed. Failure sets `open` (30 s) and `tripped` (10 min) again and deletes `probe`.
- **Order of checks** on each call: `open` → fail at once; else `tripped` → try to become the test call; else closed → call normally, with retries.
- **What the user sees** is the fallback that already exists: categorisation leaves rows Uncategorised, the coach says "busy", Explain my month says "busy", and a new entry is saved as `rate_pending` (BR-C4). An open breaker on `MODEL_MAIN` counts like its cap: the coach falls back once to `MODEL_LITE` (BR-G10).
- **Redis down:** AI calls are already refused (section 12), and Frankfurter is called with its timeout only.
- **Numbers** (5 failures, 60 s, 30 s, 10 min) are starting values to tune in F7. If no call comes for 10 minutes, `tripped` expires and the breaker starts closed again, which is acceptable.

**OpenTelemetry spans never carry prompt or description text, and database statements are recorded without parameter values** (BR-SG2, ADR-0006). Model IDs and prompt versions come from settings and `prompts/`.

**Model routing (BR-G10).** Both models have a free tier ([pricing](https://aistudio.google.com/docs/pricing)) and are listed as stable ([models](https://aistudio.google.com/docs/models)), read 2026-12-17:
| Setting | Model | Used for |
|---|---|---|
| `MODEL_LITE` | `gemini-3.5-flash-lite` | router, categorisation, question rewrite, chat summary, *easy* spending and knowledge answers |
| `MODEL_MAIN` | `gemini-3.8-flash` | budget planner, Explain my month, *hard* or unsure answers, the eval judge |

- **The choice:** the caller names the task. For spending and knowledge answers, the router's structured reply carries `agent`, `difficulty` (`easy`/`hard`; missing or invalid counts as `hard`) and `general` (for the semantic cache), so routing adds no call.
- **Fallback:** only for calls at coach priority, once, when the chosen model is at its cap or still fails after its retries, and only before any text or card has been sent to the user. The reply starts again from the user's message on the other model, so one model never has to continue the other's tool calls. The failed attempt's tool calls and results are dropped first, and both attempts share the 8-call limit, the single rewrite and the 120-second deadline. Categorisation and Explain my month don't switch models, so they can't use up the coach's share. If both models fail, the existing answers apply (BR-G6).
- **Proof:** live evals run twice, all-strong and routed, and compare score and estimated cost. `eval_runs.model_id` stores both model names. Fallback is off in recorded mode, so recordings always match.

**Prompt order (prompt caching).** Every prompt starts with its fixed part (system prompt, tool definitions) and ends with what changes (saved notes, summary, messages). Gemini reuses matching prefixes by itself, but only from 4,096 tokens on `gemini-3.8-flash` (the page gives no figure for `gemini-3.5-flash-lite`) and with no guarantee ([caching](https://aistudio.google.com/docs/caching)), so it will rarely trigger here. The number of reused tokens is written to the trace.

### 10.2 Coach graph (LangGraph)
```
user msg → input_guard (BR-SG1/SG3) ─refuse→ refusal ─┐
              │ ok                                    │
              ▼                                       │
           router ──▶ spending_analyst ─┐             │
                  ├─▶ budget_planner ───┼─▶ output_guard ⇄ stream (sentence by sentence) → END
                  └─▶ knowledge ────────┘             │
                                                      ▼
   read tools via MCP (Ed25519 user JWT, aud=mcp) · step limit 8 · tool errors → messages
   memory: AsyncPostgresSaver(thread_id = chat_threads.id)
```
- **Numbers only from tools** (BR-G1, BR-R1); tools return `pending_count` (MM6).
- **Thread checks and reply deadline** (DB_DESIGN §8, choice E): before loading memory, the api confirms under RLS that the thread belongs to the user and is not deleted (else 404), because the checkpoint tables have no RLS. Each reply runs under a hard `asyncio.timeout(120)`, so a deleted thread's checkpoints can be purged safely 5 minutes later.
- **Long chats** (BR-G8). At the start of each reply, right after unfinished tool calls are removed:
  1. When a reply finishes, its tool calls and tool results are removed from the state together; the user's message and the final answer stay. Leftovers of a stopped reply are removed the same way when the next reply starts. A budget proposal's final answer therefore states the proposed amounts, so "make food ₹4,000 instead" still has something to refer to. At the next reply, count the remaining history's tokens locally, with no API call. The limit covers this earlier history, not the tool results of the reply being written.
  2. Above the limit (starts at 4,000 tokens, as in LangChain's own [example](https://docs.langchain.com/oss/python/langchain/short-term-memory)), summarise everything except the last 3 exchanges (fewer if they are over the limit themselves), together with the previous summary, into at most about 300 tokens. Save it in the graph state as `summary` and remove the summarised messages from the state.
  3. Cut only just before a user message. A tool call is then never separated from its result, which most providers reject (same page).
  4. Every AI call, the router's included, gets: system prompt + `summary` + the remaining messages. The summary is labelled as untrusted data (BR-SG3), because it is made from chat and tool text.
  - **Amounts in the summary:** code keeps an amount only if it appears in the user's own messages being summarised, or was already kept in the previous summary, written as "the user said …". Every other amount is removed, so an old figure from the data can't be repeated as if it were current (BR-G1).
  - **If the summary call fails or is capped,** the same messages are removed and the previous summary is kept.
  - Summary and rewrite text is internal and never streamed to the user.
  - **Tool results are limited too:** `search_transactions` returns at most 50 rows plus the total count.
  - `ai.chat_messages` keeps the full chat for the screen. The summary lives only in the checkpoints, so it is deleted with the thread or the account.
- **Memory across chats** (BR-G11):
  1. The spending analyst and budget planner have a `propose_memory` tool. It checks only length and shape (1–200 characters) and returns the note. It saves nothing.
  2. **`api` then checks the amounts**, because only it can see the chat: every amount in the note must appear in the user's own messages (the same check as for summaries), otherwise the note is dropped. If it passes, `api` sends it to the browser as a `memory` event. Only the user's click saves it, through `POST /me/memories`, which masks personal details first (BR-SG2) and then checks the length. No token is needed: the endpoint can only write the user's own note, and no agent can call it.
  3. At the start of each reply, `api` reads the user's notes under RLS and adds them to the prompts of those two agents, labelled as untrusted data (BR-SG3). They are never written into the saved graph state, so deleting a note takes effect at the next message. The router and the knowledge agent don't get them.

  This is the usual split between short-term memory (one chat, in checkpoints) and long-term memory (per user, across chats) ([LangChain](https://docs.langchain.com/oss/python/concepts/memory)). LangGraph's own `PostgresStore` was considered; it keeps the user only as part of a text key and its tables have no row-level security ([source](https://github.com/langchain-ai/langgraph/blob/checkpointpostgres%3D%3D3.3.0/libs/checkpoint-postgres/langgraph/store/postgres/base.py)), so an own table fits ADR-0011 better.
- **One reply per chat:** `api` sets `coach:busy:{thread}` before saving the user's message and answers 409 if it exists. LangGraph's open-source library has no protection for two runs in one thread ([docs](https://docs.langchain.com/langsmith/double-texting)); both would start from the same state and one would be lost.
- **Output check while streaming** (BR-G3, BR-SG4; owner's choice, 2026-12-16):
  - The agent's text is held until a sentence is complete (end punctuation or a new line), checked **by code, with no extra LLM call**, and then sent as `token`. The check also sees the previous sentence, so a name split across two is caught.
  - **What counts as a hit:** two committed files in `modules/guardrails/` hold the security names (listed companies, funds, tickers) and the advice phrases ("buy … shares", "invest (more) in", "good stock", …). A sentence is a hit if it has a listed name that is **not** one of this user's stored `merchant_key`s and was **not** an argument or result of an own-data tool call in this reply, or if it has an advice phrase together with any listed name. This exemption applies only to the spending analyst and the budget planner, never to the knowledge agent, and never to a sentence with market words (share, stock, IPO, target price, dividend, returns, "on dips"). So "You spent ₹4,200 at SWIGGY" passes and "Swiggy shares are a good buy" doesn't. Tests cover both sides, including a stock question about a company that is also the user's merchant.
  - If a sentence is a hit, the model call is cancelled, that sentence is never sent, and `replace` swaps the whole bubble for the refusal. A `guardrail_events` row (`stage = 'output'`) is written, and the refusal, not the blocked text, is what gets saved in the chat and in agent memory.
  - Structured outputs (the router's choice, budget proposals) are checked whole against their schema before use and are never streamed.
- **Human-in-the-loop, safe against injection** (BR-G2, BR-M3, OWASP LLM06):
  1. `propose_budget` (MCP tool) checks the proposal (the user's own active expense categories, amounts > 0) and returns **only the budgets**, never a token.
  2. **`api` creates the token**, after the tool returns: a single-use random string bound to user + thread + the SHA-256 of the budgets (sorted by category ID, amounts as two-decimal text, so both sides hash the same bytes). It is stored hashed in Redis and goes to the browser only as an SSE `confirm` event. Because it is never part of a tool result, it can't reach the model or the saved agent memory.
  3. **`set_budget` is not given to any agent.** Only `POST /coach/threads/{id}/confirm`, called by the user's click, invokes it, with the token and the budgets from the card. `set_budget` takes the token from Redis once, checks user, thread and hash, and applies exactly those budgets; a reused token or changed budgets are rejected. The confirm endpoint calls the MCP `set_budget` tool with a fresh user-context JWT, so writes go through the same tool layer and the same checks as reads.

  A test proves the model cannot set a budget even when told to.

### 10.3 MCP server
- **Built with:** `mcp` 2.3.0, served as the Starlette app from `streamable_http_app()`. The hosting app's lifespan runs `mcp.session_manager.run()`. The app is created with `transport_security=TransportSecuritySettings(allowed_hosts=["mcp:8100", "127.0.0.1:*"])`. Without it the library accepts only localhost names and answers every call from `api` with 421 "Invalid Host header" ([source](https://github.com/modelcontextprotocol/python-sdk/blob/v2.3.0/src/mcp/server/lowlevel/server.py)). The protection itself stays on.
- **Auth:** every request needs `Authorization: Bearer <user-context JWT>` (5 min, `aud=mcp`, `typ=mcp-context`, user_id, thread_id), signed with Ed25519 by `api`. `mcp` holds only the public key, so it can check tokens but never create them (ADR-0008).
- **User identity** comes only from that token (BR-M2).
- **Tools:** all are read-only except `set_budget`, which exists for the confirm endpoint, not for agents.
- **Embeddings:** query embeddings for `search_docs` and `search_transactions` go through the LLM gateway, so quota, masking and usage apply.
- **Not reachable from the host:** no published port.

### 10.4 RAG and hybrid search
- **Knowledge library:**
  1. Chunk by heading (~500 tokens).
  2. Embed with `gemini-embedding-001`, 768 dims, `RETRIEVAL_DOCUMENT`, normalised, into `doc_chunks`.
  3. At query time, embed with `RETRIEVAL_QUERY`, then run **one raw SQL statement**: full-text top-k + vector top-k, merged with reciprocal rank fusion (k tuned from the retrieval evals).
  4. **Rerank** (BR-R7): the SQL returns the best 20 chunks; the reranker scores each (question, chunk) pair and the top 5 are kept. It runs inside `search_docs` in the `mcp` container, in a worker thread so it doesn't block other requests. The model file is added to the image at build time from a pinned revision, so nothing is downloaded at run time; CI keeps the same file in its cache. `RERANK_ENABLED=false`, or any reranker error, falls back to the first 5 hybrid results. The SQL fetches 20 in both cases, so the weak-result check always sees the best vector match.
  5. Apply the "weak result" threshold to the **best cosine similarity from the vector half**, not to the RRF score: RRF scores come from ranks and are "bounded by the number of queries being fused" ([Azure hybrid ranking](https://learn.microsoft.com/en-us/azure/search/hybrid-search-ranking)), so they don't measure relevance. The threshold is tuned on the retrieval set's no-answer queries. `search_docs` returns the chunks and a `weak` flag.
  6. **Self-correct** (BR-R8), as a step in the coach graph, decided by code:
     - not weak → answer, citing title and section
     - weak, first time in this reply → one LLM call rewrites the question into a standalone one (using the summary and recent messages), then code runs `search_docs` again with it. The new result **replaces the first one under the same message and tool-call ID**, so every tool call still has exactly one result and the weak chunks don't reach the model
     - weak again, or the rewrite fails or is capped → the fixed "I don't know" answer, with no further LLM call

     Checking the result and then acting on it is the idea of Corrective RAG ([paper](https://arxiv.org/abs/2401.15884)) and of LangGraph's [agentic RAG guide](https://docs.langchain.com/oss/python/langgraph/agentic-rag). Two things differ on purpose: the similarity score does the checking instead of an extra LLM call, to save quota, and there is at most one rewrite, where the guide's loop has no limit. The second search counts toward the 8-call step limit; if no call is left, a weak result goes straight to "I don't know".
- **Semantic cache** (BR-R9), in the coach graph between the router and the knowledge agent:
  1. **Allowed only if** the chat has no earlier messages, the router chose the knowledge agent with `general = true`, and code finds no first-person word, digit, masked detail **or unknown word** in the question. Known words come from an allow-list: a fixed list of common English words plus every word used in the guides, with first-person words, number words and example names removed **after** the two are combined, so a guide can't let them back in. This stops names, spelled-out numbers and other languages, which masking and an English word check would miss. Anything else skips the cache completely.
  2. Embed the question through the gateway and look for the nearest one in `semcache:{mode}:{version}` (Redis vector sets, [docs](https://redis.io/docs/latest/develop/data-types/vector-sets/)).
  3. **Close enough** → send the saved answer and sources, save the assistant row as usual, and add question and answer to the agent's memory, so a follow-up like "explain that more simply" works. It still counts as one of the user's 30 messages.
  4. **Otherwise** the knowledge agent answers. The answer is saved only if it is complete, cites sources and passed the output check; refusals, "I don't know" and stopped replies are never saved. It is saved under the `version` read at the start of the reply, so an answer from an old guide can't enter the new version's cache.
  - The input guard has already run, so a blocked question never reaches the cache. The answer is built only from the checked question and the shared guides: there are no earlier messages, and the knowledge agent gets no saved notes. The allow-list, not the router's flag, is what keeps personal details out.
  - The similarity limit is tuned on question pairs: same-meaning pairs should match, and none of the look-alike pairs with a different meaning (such as "good debt" and "bad debt") may match. No limit can promise this for every possible question, so it starts strict. Redis scores run from 0 (opposite) to 1 (same), so this limit is separate from the pgvector one. If Redis fails, the question is simply answered normally. The cache is off in all other eval runs.
- **Transaction search** (BR-R3/R4) fuses at the **merchant-key level:**
  1. The keyword half finds matching transactions through `description_tsv` and maps them to their `merchant_key`s.
  2. The vector half finds the nearest `merchant_embeddings`.
  3. RRF ranks the merchant keys.
  4. The user's transactions for the top merchants are returned.

  Both halves filter by `user_id`.

### 10.5 Guardrails and evals
- **Guardrails** (F14):
  - trap detection
  - PII masking
  - untrusted-data wrapping (documents, CSV descriptions, tool outputs)
  - output schema and securities check

  Every refusal writes a `guardrail_events` row (reason code only), which feeds the admin Usage page (BR-SG5).
- **Evals** (F15): `uv run task eval` runs the 20 golden questions, the categorisation set and the retrieval set. CI uses recordings and fails on a threshold or a recording miss; **CI is the only gate.**
- **Deterministic inputs (so recordings match):** recorded mode looks replies up by a hash of the prompt, so the prompt must be identical on every run.
  - Eval and CI runs seed **fixed UUIDs and fixed dates**.
  - They freeze the clock with time-machine ([PyPI](https://pypi.org/project/time-machine/)) at `EVAL_TODAY`.
  - Prompts never contain database IDs: categories are listed as numbered names, and code maps the model's number back to the category ID.
  - Re-recording happens only on purpose, with a live run, when a prompt or model changes (BR-V1).
- **Retrieval evals:**
  - **Set:** `evals/retrieval.yaml` holds 25–30 queries: 14–16 education, 9–11 transaction-search and 2–3 no-answer.
  - **Metrics:** hit@1, hit@3, MRR and nDCG@5, each reported for keyword-only, vector-only, hybrid, and hybrid + reranker. Two more results are reported for BR-R8: how many weak questions one rewrite fixes, and that every no-answer question still ends in "I don't know".
  - **CI gate:** education hit@3 ≥ 80%, and no metric more than 5 points below `evals/baselines/retrieval.json`. Recorded embeddings mean no quota is used.
  - **Reranker rule (BR-R7):** it stays on only if education MRR and nDCG@5 both improve over plain hybrid and hit@3 doesn't drop. Either way the numbers are kept, because "I measured it" is the point.
- **Live evals** (hybrid storage):
  - **LangSmith:** the golden and retrieval sets are **datasets**, which are kept indefinitely ([usage and billing](https://docs.langchain.com/langsmith/usage-and-billing)). `uv run task eval-live` runs **experiments**.
  - **Local:** `eval_runs` keeps a summary with `experiment_url`, because base traces on LangSmith Cloud expire after 14 days. `uv run task eval` in **recorded** mode on the laptop also writes a row (`mode = 'recorded'`, no `experiment_url`); CI's test database is thrown away, so CI results stay in the GitHub Actions log (PRD BR-V2).
  - **Cost check:** after the first live run, check LangSmith's usage page. Feedback sent through the SDK moves a trace to the paid extended tier only when `extend_trace_retention=true` is passed ([usage and billing](https://docs.langchain.com/langsmith/usage-and-billing)). Both the pinned langsmith 0.16.12 and the newer 0.18.0 pass **true by default** (`Client.create_feedback`, read from both packages 2026-12-18), so the app always passes `False`, and extended retention is switched off in the workspace settings as a backstop.
- **User feedback (BR-G12, owner's choice: LangSmith only):**
  - **Buttons:** 👍/👎 under each coach answer, shown only in `live` mode, because only `live` runs have a LangSmith trace.
  - **Masking (BR-SG2):** linking feedback needs the whole reply to be traced, not only the Gemini calls. The traced graph state holds the user's raw message, tool results and saved notes, which the gateway hasn't masked. So the one LangSmith client (api, worker and mcp) is built with `Client(anonymizer=mask)`, where `mask` is the same BR-SG2 function the gateway uses. The parameter exists in both the pinned 0.16.12 and 0.18.0 (`Client.__init__`, read 2026-12-18). Tracing (`LANGSMITH_TRACING`) is switched on only in `live` mode.
  - **Link to the answer:** the api makes both message IDs with Python's `uuid.uuid7()`, the user's first, so the order by ID stays right. Python guarantees order within one process ("monotonicity within a millisecond", [docs](https://docs.python.org/3.14/library/uuid.html)).
  - **One parent trace per reply:** the api opens `langsmith.trace("coach_reply", run_id=<assistant message ID>)` (the `run_id` parameter exists in 0.18.0's `run_helpers.trace`) and runs the graph inside it. If the BR-G10 fallback restarts the reply on the other model (section 10.1), both attempts are child runs of this one parent, so the score always belongs to the whole answer and no run ID is used twice. That the graph's runs nest under the parent is **Unverified**; a test in F12 checks it.
  - **Sending:** `POST /coach/messages/{id}/feedback` first checks, under RLS, that the message is the user's own assistant message, then calls `create_feedback(run_id=id, trace_id=id, session_id=<LangSmith project ID>, key="user_score", score=1|0, extend_trace_retention=False)`. The SDK says `session_id` is "required for run-level feedback; omitting it is deprecated". Only the score is sent, never text. If LangSmith is unreachable, the score is lost and the chat is unaffected.
  - **Repeated clicks:** `feedback_id` is derived from the message ID, so a second click can't add a second score. Whether it replaces the first is **Unverified**; check in F12.
  - **Into the evals:** traces stay 14 days. Within that time the owner reviews 👎 answers in LangSmith and adds the useful ones, from the synthetic demo account, to the golden dataset by hand.
  - **Not kept locally:** nothing is stored in Postgres, as the owner chose. The interview answer is "measure in production, then turn failures into eval cases".

---

## 11. Key flows

**Import (F7)**
1. `POST /imports` validates (type, 5 MB, 5,000 rows, daily limit) and computes the SHA-256.
2. The file is uploaded to storage.
3. One DB transaction: `import_jobs(queued)` + outbox(`transactions.import_requested`). The API returns 202.
4. The relay publishes to Kafka.
5. The `import-worker`:
   - checks the tombstone and sets `processing`
   - parses and validates rows, computes fingerprints (against existing and deleted)
   - applies FX per date (one range call per currency for the file's dates, then the stored rates)
   - categorises: user rules → keywords → batched LLM via the gateway → Uncategorised; a result is used only if the category is active and fits the row; on a plain `debit` or `credit` the type follows a user rule or keyword (BR-I6)
6. **One DB transaction:** lock and re-check the chosen categories, re-check the fingerprints (DB_DESIGN §8), insert rows + counts + status + outbox(`transactions.changed`) + data_version bump.
7. `budget-alerts` and `merchant-embed` consume the event.

**Re-categorise (BR-I10)**
1. `POST /imports/{id}/recategorise` → 202.
2. Outbox(`transactions.recategorise_requested`) → `import-worker` runs categorisation again on Uncategorised rows. A saved `expense` row is treated as a plain `debit` and a saved `income` row as a plain `credit`, so the type can follow a rule (BR-I6).
3. One transaction: updates + `transactions.changed` + version bump. A row the user changed in the meantime is skipped (DB_DESIGN §8).

**Dashboard (F9, BR-C5)**
1. Read `data_versions.version` (the user's data version). If a display currency is chosen, check coverage for base → display:
   - **Covered** = Redis marker `fx:range:{base}:{display}:{month}` exists. It is set after a successful range fetch for a past month, and with a TTL until 00:00 UTC for the current month. Coverage doesn't depend on which days the source publishes.
   - If not covered: one Frankfurter range call (`from` / `to`), upsert every returned rate into `fx_rates`, set the marker.
   - If Frankfurter fails: show base-currency totals with a "conversion unavailable" notice (graceful degradation), and don't cache that response.
   - Then read `fx_max_rate_date` for that pair.
2. Look up Redis `dash:{user}:{month}:{v}:{display}:{fx_max_rate_date}`. On a hit, return. A newly stored rate changes the key, so display totals are never stale.
3. On a miss, run raw SQL totals (MM2) in base currency. For the display currency, the same SQL joins `fx_rates` (base → display) **per `txn_date`**, using the latest `rate_date ≤ txn_date` (weekends and holidays use the nearest earlier rate, BR-C2).
4. Store the result (1 h) and return.

**Budget alert (F10)**
1. `transactions.changed` arrives.
2. For each (category, month) pair in the user's current month, compute spend.
3. **One DB transaction:**
   1. `INSERT INTO alerts … ON CONFLICT (user_id, category_id, month, threshold) DO NOTHING RETURNING id`.
   2. If a row is returned, insert the notification.
   3. Insert the `processed_messages` row.

   A crash can't leave an alert without its notification.

**Load sample data (F17, J1)**
1. `POST /me/sample-data` picks the persona by the `kind` of the user's template (salaried → Arjun, student → Meena, freelancer → Karthik; 422 for kind `custom`, which includes a blank template; PRD BR-T1, F17).
2. Shift its dates by whole months so the last month is the user's current month, drop rows after today, and give every row a new ID. A day that doesn't exist in the new month becomes its last day.
3. Map categories by name (unmatched → Uncategorised), fetch the rates and convert the amounts. No transaction is open yet.
4. One transaction: lock the user's `data_versions` row (`FOR UPDATE`), return 409 if any transactions exist, then rows + outbox(`transactions.changed`) + version bump.

The `seed` CLI builds users (M1), templates and personas (M2), and knowledge docs (M4); `create-admin` makes the first admin (BR-A9).

**Refresh (F2)**
1. Check the custom CSRF header, hash the cookie value and look it up.
2. Reject (401) if it is not found, `revoked_at` is set, it is expired, or its hash is in the `bl:refresh` blacklist (BR-A4). If the token is valid but the user is inactive, reject with 403 `account-disabled` (BR-A7, section 8).
3. In one transaction, lock the user first: `SELECT 1 FROM users WHERE id = :uid FOR NO KEY UPDATE`. Login, logout, password change and every revoke take the same lock before they touch tokens, so a refresh running at the same moment can't create a token that the revoke doesn't see. (`NO KEY` so that it doesn't wait for a running import.) Login also checks that the password hash is still the one it verified.
4. Run `UPDATE refresh_tokens SET used_at = now() WHERE token_hash = :h AND used_at IS NULL AND revoked_at IS NULL AND expires_at > now() RETURNING id`. This single atomic statement means two concurrent refreshes can't both win.
   - No row returned → read the token again. If `used_at` is set, this is reuse: revoke the whole family (theft detection, BR-A3), **commit**, then return 401. Otherwise it was revoked or has expired: return 401.
   - A row returned → issue a new pair in the same family: the new access token in the body, the new cookie.

**Password reset (F20, P1)**
1. `POST /auth/forgot` always returns the same message.
2. If the email exists, store `reset:{sha256(token)}` (15 min) and print the link to the server log (dev mode).
3. `POST /auth/reset` sets the new password and revokes all refresh tokens.

**Delete account (BR-S2 to S4)**
1. Check the password.
2. **One DB transaction:**
   1. Read the user's `chat_threads.id`s.
   2. `UPDATE audit_log SET target_id = NULL WHERE target_type = 'user' AND target_id = :uid`.
   3. `UPDATE dead_letters SET msg_key = NULL WHERE user_id = :uid` (the Kafka key held the user ID; data minimisation, [GDPR Art. 5(1)(c)](https://gdpr-info.eu/art-5-gdpr/)).
   4. Insert into `deleted_users` with `pending_thread_ids` = those thread IDs.
   5. Delete the user row. Cascades remove the owned rows (refresh tokens, templates, categories, transactions, budgets, alerts, notifications, jobs, threads → messages, rules, caches, merchant embeddings). `llm_usage`, `audit_log`, `guardrail_events` and `dead_letters` keep their rows with the user link set to NULL (`ON DELETE SET NULL`).
3. **After commit:**
   - add the user to the Redis tombstone set (workers drop any queued job);
   - clean up storage (prefix `users/{user_id}/`) and the user's Redis keys once right away;
   - the scheduler (section 6) repeats both and deletes the agent memory once 5 minutes have passed, so a reply that was still running can't write new checkpoints afterwards (DB_DESIGN choice E). It uses LangGraph's own `AsyncPostgresSaver.adelete_thread()` for each pending thread (the library method, which deletes that thread's checkpoints, blobs and writes; it runs on the saver's autocommit connection, so it can't join the transaction above);
   - only the scheduler sets `cleanup_done_at`, when every step has succeeded **in a run at least 20 minutes after the deletion**; otherwise it retries every 15 min. An import or export that was running can take up to 15 minutes and may still write a file, and this last run removes it.
4. All sessions are gone, because the refresh tokens were deleted with the user.

---

## 12. Reliability, scale and operations

| Concern | Design |
|---|---|
| Lost events | Transactional outbox + relay (MM5a, ADR-0002) |
| Duplicates | File hash, row fingerprints, `processed_messages`, unique alert key, idempotency keys |
| Poison messages | 3 retries with backoff → `<topic>.dlq` + `dead_letters` row → job `failed` with a visible reason |
| LLM outage / quota | Gateway fallbacks: import completes with Uncategorised; coach says "busy"; dashboard unaffected |
| FX outage | `rate_pending` + 15-min retry (BR-C4) |
| Redis loss | Caches rebuild; limits reset (acceptable locally) |
| Redis down | Caches are skipped. The active-user check, the deleted-users check and the logout check use Postgres (`is_active`, `deleted_users`, `revoked_at`). Anything that needs a limit to be safe is refused with 503: login, sign-up, forgot password, AI calls, new imports and exports. The general API limit is skipped |
| A dependency keeps failing | Circuit breaker on Gemini and Frankfurter: after 5 failures in 60 s, calls fail at once for 30 s, then one test call (section 10.1) |
| Observability | OpenTelemetry traces across api → outbox → relay → Kafka → worker and api → MCP, viewed in Jaeger; structlog JSON with `trace_id`; `/health`, `/ready` with outbox backlog; `llm_usage`; LangSmith for LLM traces (ADR-0006) |
| Phase 2 scale path | Stateless api copies behind a load balancer; more import consumers, up to one per partition (3), then more partitions; PgBouncer for the pooled app connections only (the relay and scheduler connections, which hold advisory locks, go straight to PostgreSQL; DB_DESIGN §6.3); a read replica for base-currency dashboards, with a version check; transactions partitioned by month. Details in section 12.5 |

**Back-of-envelope (design note, not a Phase 1 target):** 100k users × 60 transactions/month ≈ 6M rows/month ≈ 72M rows/year. At an assumed ~0.5 KB per row with indexes, that is ~36 GB/year, which is the point to partition by month. Imports are 5,000 rows per file in one transaction, so the number of import consumers is the scaling lever, up to one per partition (section 12.5).

### 12.1 Local resource budget (3 GB Docker limit)
| Service | `mem_limit` (starting point) |
|---|---|
| postgres | 512 MB |
| kafka (native) | 512 MB |
| api | 384 MB |
| worker | 384 MB |
| mcp (includes the reranker model) | 384 MB |
| jaeger (in-memory) | 256 MB |
| redis | 128 MB |
| **Total** | **2,560 MB (~2.5 GB), ~0.5 GB headroom** |

These limits are **estimates, not measurements**. Run `docker stats` after F1 and adjust them. React runs outside Docker.

### 12.2 Container standards
- **One multi-stage Dockerfile** for api, worker and mcp (different `command`):
  - **Build stage:** uv with cache mounts and bytecode compilation, dev dependencies left out ([uv Docker guide](https://docs.astral.sh/uv/guides/integration/docker/)).
  - **Runtime stage:** `python:3.14.11-slim` with only the virtual environment and the app.
- **Non-root user** (`USER app`, fixed UID) ([Docker best practices](https://docs.docker.com/build/building/best-practices/)). Keys are mounted read-only; `mcp` gets only the MCP public key.
- **Healthchecks** on every service:
  - postgres: `pg_isready`
  - redis: `redis-cli ping`
  - kafka: `nc -z` on the broker listener (the native image has no Kafka CLI tools)
  - api and mcp: `/health`
  - worker: a heartbeat file
- **Startup order:** app services use `depends_on: condition: service_healthy` ([Compose startup order](https://docs.docker.com/compose/how-tos/startup-order/)).
- **Base images:** pinned by version tag in Compose and by digest in CI (ADR-0009).
- **`.dockerignore`** excludes `.env`, `keys/`, `.venv`, `node_modules`, `data/` and tests.

### 12.3 Security controls and where they live
| Control | Implemented in |
|---|---|
| Argon2 hashing; passwords never logged (structlog redaction processor) | `core/security.py`, `core/logging.py` |
| Common-password check on sign-up, change and reset (PRD BR-A1): one function and one list file in the repo, compared without case; a match answers 422. No outside service is called | `core/security.py` |
| Access JWT + rotating opaque refresh token with reuse detection; logout blacklist | `modules/auth`, Redis `bl:refresh:*` |
| A key per token type: Ed25519 for access and MCP-context JWTs; opaque hashed refresh, confirmation and reset tokens; algorithm fixed in code; `aud`/`typ` checked | `core/security.py`, `uv run task keys` (ADR-0008) |
| CSRF on refresh (same-site cookie + custom header) | `modules/auth/router.py` |
| Roles: `require_user` / `require_admin` dependencies; admin has no money endpoints | `core/deps.py` |
| Ownership filter on every query and tool; 404 for others' IDs | repositories; API tests; MCP context |
| **Admin responses never include descriptions, amounts or chat text** (BR-AD1) | admin response schemas + a test |
| Rate limits and daily quotas, including failed logins per IP and forgot-password limits (PRD BR-A5, F20) | `core/ratelimit.py`, LLM gateway (MM7) |
| Upload checks; CSV formula-injection escaping | `modules/imports`, `modules/exports` |
| CORS allow-list, CSP, nosniff, frame-ancestors | `main.py` middleware; Vite dev-server headers |
| Safe Markdown rendering | `components/Markdown.tsx` |
| OWASP LLM01 / 02 / 05 / 06 / 08 / 10 | guardrails, gateway masking, confirm-only `set_budget`, MCP context, owner-filtered RAG SQL, quotas |
| Deletion cascade + storage prefix + checkpoints + anonymisation + tombstone | `modules/users` delete service; worker tombstone check |
| Audit log of admin actions | `modules/admin` |
| Supply chain: CodeQL, secret scanning + push protection, Dependabot, pip-audit, npm audit, Trivy, SHA-pinned actions | GitHub + CI (ADR-0009) |
| Postgres row-level security + composite tenant FKs + least-privilege DB roles | **Phase 1** (ADR-0011; physical design in `docs/DB_DESIGN.md`) |

### 12.4 Runbook (Phase 1)
| Situation | Signal | Action |
|---|---|---|
| Gemini quota exhausted | gateway 429s; `llm:global` ≥ cap | The app degrades by MM7 priority; switch to `LLM_MODE=fake` for development; check live limits in AI Studio |
| Kafka down | `/ready` red; outbox backlog grows | Restart the kafka container; the outbox publishes the backlog automatically |
| Poison message | Admin "Failed jobs" shows a `dead_letters` row | Read the reason, fix the data or code, re-upload (retry button is P1) |
| FX service down | `rate_pending` count rises | Nothing to do; the 15-min retry fills rates |
| Breaker open | coach and Explain say "busy"; `cb:*:open` keys in Redis | Wait: one test call after 30 s closes it. Check the provider's status page if it keeps opening |
| Memory pressure | `docker stats` near limits | Stop kafka when not working on F7, F8 or F10; adjust `mem_limit` |

### 12.5 Phase 2 scaling plan and system design patterns
**Nothing in this section is built in Phase 1**, and no Phase 1 table, endpoint or flow changes because of it.

| Pattern | Where it stands | Phase |
|---|---|---|
| Caching | Redis cache-aside and the semantic cache (sections 7, 10.4) | 1 |
| Message queue | Kafka, outbox, retries, dead-letter topics (section 6) | 1 |
| Rate limiting | Fixed windows in Redis: `rl:…:{window}`, daily quotas, global LLM cap (section 7) | 1; a second limit per IP in nginx in 2 |
| CAP theorem | The choices are in section 12 ("Redis down") and named below | 1 |
| Microservices | Not used, on purpose (ADR-0001). `imports` is the first candidate to split | Decision made |
| Scaling | Stateless api is ready; more copies and import workers below | 2 |
| Load balancing, API gateway | nginx below | 2 |
| CDN | Azure Static Web Apps below | 2 |
| Replication | Read-replica test below | 2 (laptop test) |
| Sharding | Written plan only, DB_DESIGN §12 | Not built |
| Consistent hashing | Not needed by this app; separate exercise below | Outside the app |
| Backup and restore | Azure automatic backups below | 2 (owner's choice: none in Phase 1) |

**nginx: load balancer and API gateway in one.** It sits in front of 2 `api` copies and is the only published way to the API, so nobody can go around it. It does routing, load balancing and a rough limit per IP. Sign-in, roles and the per-user limits stay in `api`. ("LLM gateway" in section 10.1 is something else: it controls calls going **out** to Gemini.) nginx sends requests to the copies in turn by default ([docs](https://nginx.org/en/docs/http/ngx_http_upstream_module.html)). Six settings are needed, or existing features break:

| Setting | Why |
|---|---|
| `client_max_body_size 6m` | The default is [1 MB](https://nginx.org/en/docs/http/ngx_http_core_module.html#client_max_body_size), so imports up to 5 MB would be refused with 413 |
| `proxy_buffering off` for the coach reply route | [Buffering is on by default](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_buffering), which can hold back a streamed reply |
| `proxy_read_timeout 150s` for the coach reply route | The default closes a connection after 60 s without data. A reply may take up to 120 s (DB_DESIGN choice E) |
| nginx **sets** `X-Forwarded-For` to the real client address, and uvicorn trusts that header only from nginx | uvicorn trusts only `127.0.0.1` by default ([source](https://github.com/encode/uvicorn/blob/0.57.0/uvicorn/middleware/proxy_headers.py)). Without this, every user seems to come from nginx's address and all share one sign-up limit (BR-A5). Setting the header, not adding to it, stops a client from faking an address. **On Azure**, Container Apps' ingress adds to the header and says "only the rightmost IP is provided by Azure Container Apps" ([ingress](https://learn.microsoft.com/en-us/azure/container-apps/ingress-overview)). So whatever receives the request (nginx, or uvicorn directly) trusts forwarded addresses only from the Container Apps environment's network, plus Cloudflare's published ranges if Cloudflare's proxy is on. Reading `CF-Connecting-IP` instead is safe only when Container Apps' IP restrictions allow Cloudflare's ranges alone; otherwise anyone could call the Azure address directly with a made-up header and get past the sign-up limit. Never trust `*`: uvicorn then takes the leftmost address, which the client can write ([source](https://github.com/encode/uvicorn/blob/0.57.0/uvicorn/middleware/proxy_headers.py)) |
| `limit_req` per IP, looser than the API's 120 per minute per user, answering 429 with `Retry-After` in the section 8 error format | The default answer is [503](https://nginx.org/en/docs/http/ngx_http_limit_req_module.html#limit_req_status). nginx uses the leaky-bucket method, a useful contrast to the fixed windows in Redis |
| `proxy_next_upstream` stays at its default | If one copy can't be reached, the other one answers. A `POST` already sent to a copy is [not sent again](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_next_upstream), so nothing is saved twice |

**Load test (Locust):** 1 copy against 2. All test traffic comes from one IP, so switch the nginx limit off during the test, and use many seeded users because of the per-user limit. Use `LLM_MODE=fake`.

**More import workers.** A worker option chooses which consumer groups a container runs, so extra containers run only `import-worker`. The relay and the schedulers stay in the main worker, each guarded by its advisory lock.
- **Limit:** each partition is read by "exactly one consumer" of a group ([Kafka design](https://kafka.apache.org/44/design/design/)). With 3 partitions, at most 3 import consumers are busy, the main worker's included. One user's imports still run one after another, because the key is the user ID.
- **Going further:** add partitions. This can move a user's key to another partition ([Kafka operations](https://kafka.apache.org/44/operations/basic-kafka-operations/)), so events around the change can arrive out of order. Consumers are already order-insensitive (section 6).
- **Azure:** Container Apps can add and remove copies by Kafka load through KEDA ([docs](https://learn.microsoft.com/en-us/azure/container-apps/scale-app)).

**CDN.** Static Web Apps serves the React files from locations around the world ([docs](https://learn.microsoft.com/en-us/azure/static-web-apps/overview)), on the free plan too ([FAQ](https://learn.microsoft.com/en-us/azure/static-web-apps/faq)).
- **Cached:** only the built React files. File names with a hash are kept for long; `index.html` is always checked again.
- **Never cached:** API answers (`Cache-Control: no-store`), and exports or uploads behind signed links.
- **Domain:** the app and the API must be subdomains of the owner's own domain (for example `app.` and `api.`). The refresh cookie is `SameSite=Strict`, so on two unrelated Azure addresses the browser wouldn't send it and users would be signed out when their 15-minute token ends.

**Read replica (laptop test).** Only dashboard totals in the base currency are read from it. Everything else stays on the main database: writes, sign-in, coach tools, and dashboards in another currency, because new exchange rates don't change the data version.
- **The risk:** a replica runs slightly behind ([PostgreSQL docs](https://www.postgresql.org/docs/current/warm-standby.html)). Example: the user adds ₹500 and the version becomes 8. The replica is still at 7, so the old total would be cached under version 8 for up to 1 hour, which breaks BR-D2.
- **The rule:** on a cache miss, first read `data_versions.version` **on the replica**, then the totals. If that version is lower than the main database's, or the replica gives any error, run the query on the main database.
- **Not a backup plan:** the replica only takes over reads. Automatic failover isn't part of this plan.
- **Azure:** replicas need the General Purpose or Memory Optimized tier; Burstable isn't supported ([docs](https://learn.microsoft.com/en-us/azure/postgresql/read-replica/concepts-read-replicas)). That is why this is tested on the laptop.

**Safety and operations on Azure (owner's choices, 2026-12-24).** Built with the Azure deploy, `BUILD_PLAN.md` section 9.

**CAPTCHA: Cloudflare Turnstile** on sign-up, and on login after several wrong tries (the number is set in Phase 2).
- **The API must check the token:** "The client-side widget alone does not protect your forms" ([docs](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/)). A token is valid for five minutes and meant for one use.
- **No Cloudflare proxy needed** ([docs](https://developers.cloudflare.com/turnstile/)). The free plan allows 20 widgets ([plans](https://developers.cloudflare.com/turnstile/plans/)).
- **CSP:** add `https://challenges.cloudflare.com` to `script-src` and `frame-src` ([docs](https://developers.cloudflare.com/turnstile/reference/content-security-policy/)).
- **Tests and CI** use Cloudflare's published test keys ([docs](https://developers.cloudflare.com/turnstile/troubleshooting/testing/)). It is off on the laptop.
- It is an extra layer. The Redis limits stay.

**Rollback: deploy the last good version again.**
- **How:** the deploy workflow takes a version (a git tag). Rolling back means running it with the last good tag: `api`, `worker` and `mcp` get that tag's recorded image digest, and the website is built from the same tag.
- **Why not only switch traffic:** Container Apps can send traffic back to an older revision in multiple-revision mode ([docs](https://learn.microsoft.com/en-us/azure/container-apps/blue-green-deployment)), but the worker receives no web traffic, so that would cover only the API.
- **Database:** never run `alembic downgrade` on the live database, because it can delete data. Expand → migrate → contract (DB_DESIGN §11) keeps the previous version working with the new tables, so only the code goes back. A bad migration is fixed with a new migration; damaged data is restored from the automatic backup ("Backups" below).
- **After it:** check `/ready`, log in and open the dashboard. Then fix the fault on a branch as usual.
- **Practise it once** in Phase 2 and write down how long it took.

**Monitoring: Azure Monitor and one alert.** Jaeger stays the laptop tool.
- **Logs:** the containers' JSON logs go to a Log Analytics workspace ([docs](https://learn.microsoft.com/en-us/azure/container-apps/log-monitoring)). The first 5 GB a month are free per billing account ([prices](https://azure.microsoft.com/en-us/pricing/details/monitor/)).
- **Traces:** the Container Apps managed OpenTelemetry agent sends them to Application Insights. The agent accepts **only gRPC** ([docs](https://learn.microsoft.com/en-us/azure/container-apps/opentelemetry-agents)) and the app exports over HTTP, so Phase 2 adds the gRPC exporter, chosen by a setting (ADR-0006 amendment). Application Insights takes no metrics from the agent; the Prometheus item in PRD section 13 is unchanged.
- **Alert:** one standard availability test calls `/ready` from outside and emails the owner when it fails and again when it recovers ([docs](https://learn.microsoft.com/en-us/azure/azure-monitor/app/availability)). Terraform creates and destroys it with the demo, so a destroyed demo sends no false alarm.
- **Privacy:** the rules for logs and spans don't change (BR-SG2, ADR-0006): no amounts, descriptions, chat text or tokens.
- **Unverified, to check in P2.0:** the price per availability test run, and whether the managed agent is still in preview.

**HSTS** tells browsers to use HTTPS only. The API and the website send it on Azure, never on the laptop, which uses plain HTTP.
- **Start short:** one day (`max-age=86400`), then longer once HTTPS works on both addresses. No `preload`, which "can have PERMANENT CONSEQUENCES" ([OWASP](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Strict_Transport_Security_Cheat_Sheet.html)).
- **Where:** the API middleware, and `globalHeaders` in `staticwebapp.config.json` for the website ([docs](https://learn.microsoft.com/en-us/azure/static-web-apps/configuration)). That page doesn't name HSTS, so check the header in the browser after the first deploy.

**CAP theorem: what the app chooses.** When parts of a system can't reach each other, it can stay fully correct or stay available, not both.

| Data | Choice | What happens |
|---|---|---|
| Money data (PostgreSQL) | Correct first | One main database takes every write. If it's down, requests that need it fail instead of showing numbers that may be wrong |
| Limits for sign-in, AI, imports, exports (Redis) | Safe first | Redis down → 503 |
| Caches (Redis) | Available first | Redis down → skip the cache and use PostgreSQL |
| Budget alerts, merchant embeddings (Kafka) | Correct a little later | The outbox keeps the event until Kafka is back |

In the strict sense CAP is about copies of the same data on several machines. Phase 1 has one PostgreSQL, one Redis and one Kafka broker, so there it describes failure behaviour; the replica above is the first real case.

**Consistent hashing.** With "hash modulo N", adding one server moves most keys. Consistent hashing moves only about 1 in N.
- **In this app:** nothing needs it. The api is stateless, and there is one Redis. Kafka uses hash modulo the partition count ([aiokafka source](https://github.com/aio-libs/aiokafka/blob/v0.15.0/aiokafka/partitioner.py)), and Redis Cluster uses hash slots, not consistent hashing ([docs](https://redis.io/docs/latest/operate/oss_and_stack/management/scaling/)).
- **Where it fits:** sending each user to the same server out of several, for example `hash … consistent` in nginx.
- **To learn it:** a small Python exercise outside the app that compares how many keys move under both methods.

**Backups (Phase 2 only, owner's choice 2026-12-18).**
- **Phase 1:** no backup. All data is synthetic, and the seeder (F17) can create it again. If the Docker volume is lost, run migrations and the seed again.
- **Phase 2:** Azure Database for PostgreSQL makes automatic backups with point-in-time restore. Retention is 7 days by default and can go up to 35, and backups are encrypted at rest with AES-256 ([docs](https://learn.microsoft.com/en-us/azure/postgresql/backup-restore/concepts-backup-restore)).
- **What else holds data:** Redis has only caches and counters (section 7). Kafka messages come back from the outbox and the 30-minute re-queue. Uploaded files can be uploaded again, and exports expire after 24 hours anyway.
- **Restore test:** once in Phase 2, restore to a new server, then check row counts and `alembic current`. A backup is only proven by a restore.
- **Interview words:** how much data can be lost is the RPO; how long a restore takes is the RTO. Measure the RTO in the restore test.
- **If a manual copy is ever made:** `pg_dump` must run as `mc_owner`, because pg_dump turns row security off and stops with an error for a role that can't bypass it ([pg_dump](https://www.postgresql.org/docs/current/app-pgdump.html)).

**Laptop memory (3,072 MB limit, estimates from section 12.1).** Run these tests one at a time:

| Test | Adds | Total | Stop first |
|---|---|---|---|
| 2 api copies + nginx | 384 MB + nginx | 2,944 MB + nginx | Jaeger (frees 256 MB) |
| 2 extra import workers | 768 MB | 3,328 MB | Jaeger and mcp (frees 640 MB) |
| Read replica | 512 MB | 3,072 MB | Jaeger and mcp (frees 640 MB) |

Each extra `api` copy also opens 7 more database connections and each worker up to 2 (DB_DESIGN §6.3), still far below PostgreSQL's limit of 100.

**Phase 2 acceptance:** a 5 MB import passes through nginx; a coach reply arrives sentence by sentence; two clients with different addresses have separate sign-up and login limits, on the laptop and on Azure; stopping one api copy doesn't stop the app; with the replica paused, a new entry shows in the dashboard at once; three import workers never process the same job twice; one rollback has been practised and timed; stopping the API on Azure sends the "app is down" email; sign-up without a valid Turnstile token is refused by the API.

**Unverified, to check when Phase 2 starts:** the nginx version to pin, how Container Apps spreads requests between copies, and the extra hours for this plan.

### 12.6 Patterns by name (for interviews)
These already exist in the design; this table only names them.

| Name | Where it is in Money Coach |
|---|---|
| ReAct loop | Each agent thinks, calls a tool, reads the result and repeats, with an 8-step limit; tool errors go back as messages (section 10.2) |
| Leader election | A Postgres advisory lock keeps exactly one outbox relay and one scheduler running, and another instance takes over after a restart (section 6) |
| Distributed lock with an owner | `coach:busy:{thread}`: set only if absent, released only by its owner in one Lua step (section 7) |
| Pub/sub fan-out | `transactions.changed` goes to two consumer groups, `budget-alerts` and `merchant-embed` (section 6) |
| Bulkhead | `api`, `worker` and `mcp` are separate processes with separate connection pools, so a slow import can't use up the API's connections (DB_DESIGN §6.3) |
| Fail fast | The circuit breaker (section 10.1) |
| Backpressure | Per-user daily quotas, the 70/80/90/100% tiers of the global LLM cap, Kafka holding messages until a worker is free, and the 5,000-row limit per file |
| Transaction isolation | PostgreSQL's default, Read Committed ([docs](https://www.postgresql.org/docs/current/transaction-iso.html)), plus explicit row locks where order matters and optimistic locking (`row_version`) for edits (DB_DESIGN §8) |
| SLOs | The latency targets in section 1.2 (CRUD p95 < 300 ms, cached dashboard p95 < 150 ms, first coach sentence < 3 s), measured locally. Phase 1 has no error budget or alerting; Prometheus is Phase 2 |
| Temperature | **Not set.** Google deprecated `temperature`, `top_p` and `top_k` on Gemini 3.5 Flash-Lite and 3.8 Flash; in-range values are ignored and future models may refuse them ([Gemini 3 docs](https://ai.google.dev/gemini-api/docs/gemini-3), read 2026-12-18). Consistent answers come from structured output with schemas, fixed prompts, numbered category names and recorded mode |
| Saga, CQRS, event sourcing | Not used: each change is one database transaction plus its outbox events, and the dashboard reads the same tables it writes |

---

## 13. Testing and CI
- **Unit:** services, `extract_merchant` (30+ samples), fingerprints, MM2 formulas, guardrails, token rules.
- **Contract:** regenerated event JSON Schemas must match the committed files, and every consumer parses its producers' example messages (ADR-0007).
- **API:** httpx ASGI client against a test database, covering every acceptance line in the PRD. That includes cross-user 404s (also on edits with `If-Match`), 428 and 412 on edits, `set_budget` never running without the confirm click, admin responses free of money data, and token-confusion rejections (ADR-0008).
- **Integration:**
  - outbox crash-recovery
  - DLQ + `dead_letters` row
  - consumer idempotency (same message twice)
  - refresh-token reuse
  - sign-in limits: 20 failed logins from one IP on different emails → the 21st gets 429, also after a successful login in between; forgot password: the 4th request for one email in an hour → 429, the same for a known and an unknown email (PRD BR-A5, F20)
  - common password → 422 on sign-up, change and reset, in any letter case (PRD BR-A1)
  - sample data: persona by template kind, 422 for kind `custom`; `GET /me` `has_transactions` flips after the first row (PRD BR-D5, F17)
  - disabled account: wrong password → generic answer, right password → 403 `account-disabled`, refresh → 403 `account-disabled`; admin login → no onboarding (PRD BR-A7, BR-A10)
  - an output-guard hit in a later sentence: the blocked sentence never appears in the stream, and `replace` is sent
  - masking, quotas and `llm_usage` rows in `fake` mode
  - a 40-message chat: the earlier history in every prompt stays under the limit, no tool call is left without its result, and the summary holds no amount except those the user typed
  - weak search results: exactly one rewrite and two searches, then an answer or "I don't know"
  - the reranker switched off or failing: the coach still answers from the hybrid results
  - an event published before its consumer group exists is still processed
  - the MCP server answers when called as `http://mcp:8100` (checked in Compose, not only in-process)
  - a re-categorisation doesn't overwrite a category the user fixed meanwhile; an import finishing after a merge uses the target category
  - two messages sent to one chat at once: one reply, one 409
  - a password change during a refresh leaves no valid token
  - a failed job's reason contains no description or amount
  - semantic cache: a second user gets the saved answer to a general question; a question with "my", a number or earlier messages never reads or writes the cache; a name or a Hinglish question skips it; a changed guide is never answered from old entries
  - saved notes: a note holding an amount from a tool result is never offered; user A never sees or uses user B's; a note is used in a new chat and not after deletion; a "remember" instruction hidden in a CSV description saves nothing without a click
  - model routing: easy, hard and unsure questions use the right model; at the strong model's cap the coach falls back once, and categorisation doesn't
  - circuit breaker: 5 failures in 60 s open it and the next call fails at once; after 30 s exactly one test call goes through, with no retries, even when `fails` has already expired; a failed test opens it again; a 429, a refused quota or a cancelled call never opens it; an open `MODEL_MAIN` breaker makes the coach fall back once
  - feedback: a score on another user's message or on a user message → 404; in `fake` mode → 404; the LangSmith call always passes `extend_trace_retention=False` and `session_id`; a reply containing a card number sends only the masked form in every traced run (checked on the captured trace payload); after a model fallback the score goes to the one parent run
  - trace continuity across outbox and Kafka (ADR-0006)
  - the aiokafka ↔ Kafka 4.4 smoke test (ADR-0004)
- **Frontend:** Vitest + Testing Library + msw for the hand-written screen and the auth re-try logic.
- **CI (GitHub Actions, public repo `money-coach`, ADR-0009):**
  0. `uv run task keys` creates **throwaway** Ed25519 keys for the run (never committed)
  1. ruff → mypy → pytest (unit, API, contract), with Postgres (`pgvector/pgvector:1.0.0-pg18`) and Redis **service containers**, reached at `localhost:<port>` ([GitHub service containers](https://docs.github.com/en/actions/use-cases-and-examples/using-containerized-services/about-service-containers)). The MCP server runs **in-process**: its Starlette app from `streamable_http_app()` is called through an httpx ASGI transport at `http://mcp:8100` (an allowed host name), so no extra process is needed
  2. **integration job** with service containers for Postgres, Redis and Kafka (runs on GitHub's machines, no laptop RAM)
  3. evals (recorded), with the same Postgres and Redis service containers
  4. frontend lint, typecheck and test
  5. image build → Trivy scan, plus pip-audit and npm audit

  GitHub-side: CodeQL, secret scanning with push protection, Dependabot. Actions are pinned to full commit SHAs, and permissions are read-only by default. CI never calls Gemini or Frankfurter; FX comes from a fixture.

---

## 14. Decisions (ADRs)
| ADR | Title | Status |
|---|---|---|
| [0001](decisions/0001-modular-monolith-worker-mcp.md) | Modular monolith + worker + internal MCP server | Accepted |
| [0002](decisions/0002-transactional-outbox-kafka.md) | Transactional outbox with a polling relay to Kafka | Accepted |
| [0003](decisions/0003-postgres-driver-psycopg.md) | psycopg 3 as the single Postgres driver | Accepted |
| [0004](decisions/0004-kafka-client-aiokafka.md) | aiokafka, with a day-1 Kafka 4.4 compatibility test | Accepted |
| [0005](decisions/0005-version-baseline-2026-12.md) | Version baseline: Python 3.14.11, PostgreSQL 18 (amended from 19 on 2026-12-23), TypeScript 6.0.3 | Accepted |
| [0006](decisions/0006-opentelemetry-tracing.md) | OpenTelemetry tracing with Jaeger | Accepted |
| [0007](decisions/0007-versioned-cloudevents-contracts.md) | Versioned CloudEvents contracts (Kafka binary mode) | Accepted |
| [0008](decisions/0008-jwt-keys-per-token-type.md) | Separate signing keys per token type; Ed25519 for the MCP context | Accepted |
| [0009](decisions/0009-ci-supply-chain-public-repo.md) | CI supply-chain security on a public repo (`money-coach`) | Accepted |
| [0010](decisions/0010-terraform-for-phase-2.md) | Terraform (OpenTofu-compatible) for Phase 2 | Accepted (Phase 2 stub) |
| [0011](decisions/0011-database-isolation-rls-roles.md) | Database isolation: composite FKs, RLS in Phase 1, least-privilege roles | Accepted (2026-12-15); D9 roles confirmed by the owner |
| [0012](decisions/0012-database-conventions.md) | DB conventions: schemas per domain, text + CHECK, no partitioning yet, rounding, optimistic locking | Accepted (2026-12-15) |

**Open questions:** none. Repo: `money-coach`, public. Interview date: none yet, so the PRD milestone order M1 → M5 stands.

---

## 15. Differences from PLAN.md v2 (the PRD wins)
| Topic | PLAN v2 (2026-12-14) | PRD v1.3 / this design |
|---|---|---|
| Hours | ~40–45 h | ~88.5 h (73.5 h PRD + 9.5 h gap review + 5.5 h database design, ADR-0011/0012) |
| Load balancer (nginx, 2 copies), load test | Phase 1 | **Phase 2** |
| Multi-agent, MCP, outbox, refresh rotation | Stretch | **P0** |
| R2 | Phase 2 | Phase 1, behind `Storage` with a local fallback |
| Money column | NUMERIC(12,2) | NUMERIC(14,2) |
| New in the PRD | — | Admin role, templates, FX (Frankfurter), exports, notifications |
| Project folder | `D:\money-coach` | `D:\Info_Mind_AI` |

---

## 16. Industry-standard gap review (2026-12-15, closed)
An independent reviewer compared the design with the tools industry teams use; each item was decided one at a time by the owner.

| # | Gap | Industry standard | Decision |
|---|---|---|---|
| B | Python 3.15 blocks onnxruntime, presidio | N-1: Python 3.14.11 | ✅ Accepted (ADR-0005) |
| 1 | Retrieval eval too thin | hit@k, MRR, nDCG, separate from generation metrics | ✅ Accepted (section 10.5) |
| 2 | JWT keys unspecified | A key per token type; asymmetric for MCP (RFC 8725) | ✅ Accepted (ADR-0008) |
| 3 | No event versioning | CloudEvents + versioned types + JSON Schema contract tests | ✅ Accepted (ADR-0007) |
| 4 | Docker hygiene unspecified | Multi-stage, non-root, healthchecks | ✅ Accepted (section 12.2) |
| 5 | No CI supply-chain security | Dependabot, CodeQL, secret scanning, pip-audit, Trivy, SHA pins | ✅ Accepted (ADR-0009) |
| 6 | No distributed tracing | OpenTelemetry + Jaeger | ✅ Accepted (ADR-0006) |
| A | Custom live-eval store | LangSmith datasets + experiments | ✅ Hybrid (section 10.5) |
| 7–12 | Prometheus, Testcontainers, reranker, promptfoo, Sentry, Playwright | — | **Phase 2**, in this order: Playwright → Prometheus → Sentry → Testcontainers → promptfoo. The reranker moved to Phase 1 on 2026-12-17 (~11 h was the estimate for all six) |
| — | IaC | Terraform | ✅ Accepted (ADR-0010) |

Kept on purpose: the custom LLM gateway (MM7 priorities); hand-written JWT auth (a learning goal; "in production I'd use an OIDC provider"). Not used in Phase 1: Kubernetes, feature flags, Presidio.

---

## 17. Verification log
**PRD traceability audit (2026-12-15):** an independent reviewer checked 187 requirements:
- F1–F20, MM1–MM8 and MM5a
- 96 business rules
- the roles, security and non-functional tables
- screens S1–S20 and journeys J1–J10

before v1.1:

| Result | Count |
|---|---|
| Covered | 134 |
| Partly covered | 44 |
| Not covered | 9 |
| Must-fix issues | 11 |
| Minor issues | 37 |

**All findings are applied in v1.1.** The main changes:
| Area | Change in v1.1 |
|---|---|
| Sample data, seed, first admin (F17, BR-A9) | `POST /me/sample-data`, `seed` module + CLI (sections 4, 8, 11) |
| **Budget confirmation safety (BR-G2, BR-M3)** | Token hidden from the model; sent to the UI as an SSE `confirm` event; `set_budget` callable only by the confirm endpoint (section 10.2) |
| Dead letters (BR-S4, S19) | `dead_letters` table; DLQ topics keep messages at most 7 days (`retention.ms` 5 d + `segment.ms` 1 d) (sections 5, 6) |
| Refusal log (BR-SG5) | `guardrail_events` table (section 5) |
| LLM usage | The gateway is the single writer; `chat.completed` removed (sections 6, 10.1) |
| Coach threads (BR-G4) | Message history endpoint; `updated_at`; thread delete removes checkpoints |
| Categories (BR-T3) | `DELETE /categories/{id}` with 409 when in use |
| Network (BR-M2) | Normal bridge network; isolation = no published port + JWT; mcp uses the gateway |
| Display currency (BR-C5) | Per-date conversion in SQL; currency in the cache key (sections 7, 11) |
| Re-categorise (BR-I10) | New topic; endpoint returns 202 |
| Hours | ~83 h stated (section 1.3) |
| Minor | Accessibility; currency setting; duplicate-warning contract; local signed links; merchant-level fusion; span masking; idempotency-key store; reset-token key; admin and role dependencies; BR-AD1; storage deletion; RLS → Phase 2 (later reversed: RLS is Phase 1, ADR-0011); DLQ/processed-message clean-up; version bump moved last; RAM arithmetic; stale request-ID and envelope text; P1 → Phase 2 labels; ADR-0004 fallback; CI integration job |

**Re-audit of v1.1 (2026-12-15):** a second independent reviewer confirmed **12 of 12** finding groups fixed. Its fresh pass found 12 more small mismatches, all applied the same day:
- the planner no longer lists `set_budget` (PRD F12)
- "internal network" wording changed to "no published port"
- display currency converted on the server
- weekend/holiday rates use the latest `rate_date ≤ txn_date`
- query embeddings count at coach priority in the PRD's MM7
- retrieval set counts add up to 25–30
- `ON DELETE SET NULL` for `guardrail_events` and `dead_letters`
- the unused "all uncategorised" payload removed
- `mcp` and `jaeger` added to the PRD's Compose lists
- ADR-0001 hours updated
- PRD header bumped to v1.3
- `evals` module listed; 422 for sample data on a blank template; confirm endpoint calls MCP `set_budget` with a fresh context JWT

**Gatekeeper audit (2026-12-15):** a third independent reviewer (187 requirements, 52 rules checked in depth) returned NO-GO with 2 must-fix and 14 minor gaps. All 16 are applied:
- **Must-fix:** the delete-account foreign keys and the delete flow (one transaction, `ON DELETE SET NULL` for kept rows, checkpoints read before the user row goes); the Vite proxy now points to `localhost:8000`.
- **Minor:**
  - two-argument `to_tsvector` for generated columns
  - DLQ `segment.ms`
  - full refresh checks with an atomic reuse test
  - alert + notification + `processed_messages` in one transaction
  - consumer dedupe inside the job transaction
  - MM7 tiered thresholds
  - time-zone change event
  - Kafka key wording in the PRD
  - milestone hours to ≈ 83
  - PRD v1.3 header
  - database service containers in CI
  - FX rates always stored, with the rate date in the dashboard cache key
  - row lock for sample data
  - base currency set only in onboarding

**Fourth audit (2026-12-15):** confirmed the 16 fixes above. It found 2 must-fix and 13 minor gaps, each checked against a source before being applied:
- budget/category writes bump the version (Microsoft cache-aside pattern)
- deterministic eval inputs (fixed IDs and dates, time-machine, numbered category names)
- a single outbox relay that keeps order, plus order-insensitive consumers (microservices.io outbox pattern; this replaced a first draft, "order is best-effort", which the source contradicted)
- the "I don't know" threshold on vector similarity, not RRF (Azure hybrid ranking)
- normalised description = merchant key
- FX coverage marker with graceful fallback
- cross-tab refresh under Web Locks + BroadcastChannel (MDN, Auth0 rotation)
- retried account clean-up through LangGraph's own `adelete_thread()` (this replaced a first draft using raw SQL on library tables; retry pattern)
- dead-letter `msg_key` cleared (GDPR Art. 5(1)(c))
- onboarding exactly once (RFC 9110 409)
- throwaway CI keys + in-process MCP app
- DLQ `retention.ms` 5 days (Kafka topic configs)
- 409 for an in-flight duplicate upload
- LLM cap per model family (Gemini rate limits)

**Fifth, targeted check (2026-12-15):** 13 of 15 fixes were confirmed outright. The other 2 had stale wording elsewhere, now fixed: ADR-0002 now says one relay instance, and §10.1 names the per-model-family Pacific-day cap. Also fixed:
- DLQ "at most 7 days" wording in §17 and the PRD
- the import index widened to `status <> 'failed'`, so the database blocks racing duplicate uploads
- the endpoints allowed before onboarding are listed

A final search of all documents for the replaced wording found none outside this history log. **Verdict: GO.**

**Pre-build gap review, `GAPS.md` (2026-12-16, v1.2):** each item was checked against these documents, the pinned library source and live services before any change. Applied here:
- edit contract: `If-Match`, 428, 404 vs 412, bulk versions (H1)
- the LLM gateway runs every step in every mode (H2)
- `api` creates the budget confirmation token; confirm body defined (H3)
- sentence-by-sentence output check with a `replace` event (H4, owner's choice)
- `consumer_group`, embedding catch-up job (M1); poll interval for long imports and tombstone check on every attempt (M5)
- past-month budgets are read-only; `POST /templates/copy` marked as not built

Found while checking, and also fixed: section 11 deleted agent memory right after an account deletion, which contradicted the 5-minute wait in DB_DESIGN choice E; and the scheduler list lacked the thread purge and the refresh-token clean-up. Items that turned out not to be gaps (M2, M7) are explained in `GAPS.md` section 6. These are corrections inside accepted decisions, so no new ADR was created. The "Verdict: GO" above predates this review.

**AI techniques added (2026-12-17, v1.3, owner's request):** reranking (BR-R7), self-correcting search (BR-R8) and long chats (BR-G8), after comparing the design with common interview topics. Graph RAG, fine-tuning, text-to-SQL and self-hosted models were considered and left out. No table changes were needed. An independent check found one medium problem (the last 3 exchanges alone could exceed the limit); it was fixed, and the re-check gave GO on paper. They are recorded here and in sections 10.2 and 10.4; the owner chose not to add an ADR file. Still **Unverified**, to check in F11: the reranker's real memory use and speed on this laptop, and how `langchain[mcp]` passes the `weak` flag to the graph. Loading the model without a download is confirmed (`specific_model_path`, [source](https://github.com/qdrant/fastembed/blob/v0.10.0/fastembed/common/model_management.py)).

**More AI techniques (2026-12-17, v1.4, each chosen by the owner):** model routing (BR-G10, section 10.1), semantic cache for guide questions (BR-R9, section 10.4) and memory across chats (BR-G11, section 10.2). What changed in the existing design: the global LLM cap is counted per model instead of per model family, and the database has one new table, `ai.user_memories`. No existing table, column or flow was removed. An independent check found two medium problems: names and other languages could have entered the shared cache, and the amount check for notes sat where the chat can't be read. Both are fixed. **Unverified**, to check in F11–F12: expiry on a Redis vector set, and the live free limits of both chat models (R2).

**Final pre-build review (2026-12-17, v1.5):** two new independent reviewers read all three documents in full, one for features and flows, one for security, failures and SQL. They found 2 high and 9 medium gaps. Each was confirmed in the documents and, where it depends on a library, in that library's source, then fixed:
- **High:** consumers could skip events published before they joined (section 6); the MCP server would have refused every call from `api` (section 10.3).
- **Medium:** corrected manual entries counted twice on import (BR-C8); one odd row could fail a whole file (BR-I5); old decisions saved over newer edits (DB_DESIGN §8); two replies at once in one chat; a token surviving a revoke (section 11, Refresh); transaction data in error text; normal spending answers blocked by the securities check (section 10.2); sample data without current dates; no result shown after re-categorising.

The same reviewers then re-tested every fix. They found two more medium points in the fixes themselves (a spending question with no results was refused; old entries in an archived category couldn't be edited). Both are fixed. **Result: GO on paper.** The SQL still has to be run on a real database.

**Phase 2 scaling plan (2026-12-17, v1.6, owner's request):** the three documents were checked against 12 common system design patterns. 3 were fully covered, 2 planned for Phase 2, 5 partly covered and 2 not covered (microservices on purpose, and consistent hashing). Section 12.5 now covers all of them. The check also found two wrong lines in the Phase 2 notes, both fixed: "more consumers per partition" isn't possible in Kafka, and a read replica as first written could have cached old totals. Nothing in Phase 1 changed. The nginx, Kafka, PostgreSQL, uvicorn and Azure facts were read from their official docs or source the same day.

**Review of v1.7 (2026-12-18, v1.8):** two new independent reviewers read all three documents in full. They found 0 high and 7 medium points; 5 were confirmed in the documents and official sources and fixed, all in the v1.7 additions or Phase 2 notes:
- the breaker couldn't detect Half-Open, because `fails` could expire before `open` (section 10.1, new `tripped` key, single-attempt test call, cancelled calls never count);
- feedback needed whole-reply tracing, which would have sent unmasked graph state to LangSmith (`Client(anonymizer=…)`, section 10.5);
- a model fallback would have reused one run ID (one parent trace per reply);
- on Azure the real client IP would be lost behind the ingress (section 12.5);
- PgBouncer in transaction mode can't hold the relay's and schedulers' advisory locks (DB_DESIGN §6.3).

Rejected after checking: "0.16.12 would fail on `extend_trace_retention`" (both versions have it, default true) and "account deletion skips deleted threads" (the step reads every thread, and the RLS policy doesn't hide soft-deleted ones).

**Five interview gaps (2026-12-18, v1.7, each chosen by the owner, asked one at a time):**
- **Circuit breaker + jitter:** hand-written in the gateway, with shared state in Redis (section 10.1); consumer retries also use full jitter (section 6).
- **User feedback:** 👍/👎 sent to LangSmith only (BR-G12, section 10.5). While checking, the langsmith 0.18.0 source showed that `create_feedback` extends trace retention by default, which costs money, so the app passes `False`. This also settles the earlier **Unverified** cost note.
- **Backups:** Phase 2 only, with Azure's automatic backups (section 12.5).
- **Zero-downtime migrations:** DB_DESIGN §11 already had expand → migrate → contract for renames. My first review missed it. The rule now covers drops and type changes too, and says why Phase 2 needs it.
- **Patterns by name:** section 12.6. While checking, Google's Gemini 3 docs showed that `temperature` is deprecated on both chat models, so the design doesn't set it.

No existing table, column, endpoint or flow was removed or changed in behaviour. The new endpoint and the breaker keys are additions. The extra hours (about 1.5 h for the breaker and about 1 h for feedback) are not estimated into the total.
**Version note:** langsmith is now 0.18.0 on PyPI (released 2026-12-17); section 3 pins 0.16.12 from 2026-12-15. Re-check versions before each milestone, as section 3 says.

**Versions:** re-checked against the registries on 2026-12-15; no changes since the first check.

**List paging and order (2026-12-21, v1.9, each rule decided by the owner, asked one at a time):** a UI/UX audit of the Stitch screens found 8 lists that grow over time with no paging, page size or sort order in any document. Only `GET /transactions` (BR-L1) and the chat messages had a cursor. Fixed in PRD v1.10 section 7.4 (LR1–LR4) and here in sections 5 and 8:
- **Paging:** `?cursor` + "Load more" on imports, exports, notifications, chat list, admin users, admin usage, admin evals and admin failed jobs. The answer shape `{items, next_cursor}` is written down here for the first time; it applies to `GET /transactions` too.
- **Page size:** 20, with transactions staying at 50.
- **Order:** newest first with `id` as tie-breaker. The chat list is by `updated_at`, which section 5 already indexed; admin users are by sign-up time.
- **Category order:** template order everywhere (LR4). S9 Budgets had been sorted by % used, which no document defined.
- **Memories are not paged:** the existing 20-note limit already keeps them on one page (owner's choice).
- **Indexes:** each list's index now ends with `id`. One is new: `users (created_at desc, id desc)` (DB_DESIGN v1.10).

**UX review fixes (2026-12-21, v1.10, each decided by the owner, asked one at a time):** an independent UI/UX review of the 25 final screens found 5 must-fixes and about 30 should-fixes. The endpoint and data changes are:
- **New endpoint:** `POST /categories/{id}/restore`. Archiving also ends the category's budget from the current month (PRD BR-T10).
- **New query options:** `GET /admin/users?email=`, `GET /admin/failed-jobs?user_id=` / `?job_id=`, and the `import_job_id` filter on `GET /transactions`. Each uses an existing index, except job ID, which scans at most 7 days of rows.
- **Wider answers:** `GET /admin/usage` adds error and limit-reached counts; `eval_runs.scores` has a fixed per-metric shape.
- **Limits written down:** guide uploads (1 MB, title 1–120, slug from the title) and custom fields (PRD BR-T11).
- **Screen-only rules** (no API change): dates and negative amounts (PRD SR1, SR2), UTC on admin screens (SR3), `SUPPORT_EMAIL` (SR4), admin loading skeletons (SR5), the paused Undo toast (BR-C10), the expired budget card (BR-M3), chat titles (BR-G4), the "99+" badge (BR-B6).
- **No new index or table.** DB_DESIGN v1.11 adds a title check on `knowledge_docs` and notes for the rest.
- **Last page:** each list query reads one row more than the page size. That extra row is not returned; it only shows whether `next_cursor` is needed. `GET /transactions` now reads 51 rows for this reason (DB_DESIGN section 7).
- **Three follow-up items, decided by the owner the same day:**
  - A usage "day" is a **UTC** day (PRD LR2a). This was the owner's choice over the suggested Pacific time. The global LLM cap still counts per Pacific-time day (section 7), so the table doesn't line up exactly with the cap's days.
  - Chat messages load **20 at a time** (PRD LR2).
  - S16 default templates and S17 knowledge library are **not paged**: every row, A to Z (PRD LR1).

**Build-readiness decisions (2026-12-23, v1.11, each decided by the owner, asked one at a time):** a check of the final screens and the docs before F1 found two auth rules the docs left open.
- **Disabled account (PRD BR-A7):** before, refresh answered a disabled user with the same 401 as an expired token, so the client could not choose between the session-ended page and the disabled-account page. Now login (after the password matches), refresh and every authenticated call answer 403 `account-disabled` (section 8). A wrong email or password still gets the one generic answer, so the rule leaks nothing about which emails exist.
- **Admins (PRD BR-A10):** an admin lands on `/admin/users` and skips onboarding; "Change password" in the admin account menu uses the existing `POST /auth/password` (section 9). No new endpoint, table or index; DB_DESIGN is unchanged.

**Remaining doc decisions (2026-12-23, v1.12, each decided by the owner, asked one at a time):** the nine doc items left from the final screen audit.
- **API changes:** `GET /me` returns `has_transactions` (PRD BR-D5); `GET /templates/defaults` lists every default that is not retired, A to Z, with its `kind` (PRD F3, BR-T1); `GET /transactions` filters `source` including `sample` (PRD BR-L2); `POST /me/sample-data` picks the persona by template kind, and `custom` gets 422 (PRD F17).
- **Evals:** local recorded runs are saved in `eval_runs` as well as live runs (PRD BR-V2, section 10).
- **Doc-only, no API change:** the second BR-T10 is now BR-T12; name limits BR-T13 (template 1–80, category 1–60) and chat title 1–120 (BR-G4) were already database checks; S8 status words; "failed jobs" in PRD 4.2 (3 retries stays, section 6); MM6 no longer puts the pending count inside alerts.
- **No new table or index.** DB_DESIGN v1.12 adds notes only.

**Security re-check (2026-12-23, part of v1.12, approved by the owner):** the owner asked whether reported Node.js 25/26 vulnerabilities affect the stack. Node.js moves to 26.15.1; the other findings are in section 3.4. ADR-0005 is amended to 26.15.1 the same day (owner's OK): a patch update inside the same decision, not a new one.
- **Sources:** [Node JSON.parse advisory](https://nodejs.org/en/blog/vulnerability/december-2026-json-parse-vulnerability) · [Node 9 Dec releases](https://nodejs.org/en/blog/vulnerability/december-2026-security-releases) · [Node EOL](https://nodejs.org/en/about/eol) · `nodejs.org/dist/index.json` · python.org releases API and [3.14.11 changelog](https://docs.python.org/release/3.14.11/whatsnew/changelog.html) · [PostgreSQL security](https://www.postgresql.org/support/security/) · [Redis releases](https://github.com/redis/redis/releases) · [Kafka CVE list](https://kafka.apache.org/community/cve-list/) · [Jaeger releases](https://github.com/jaegertracing/jaeger/releases) · [Docker Desktop release notes](https://docs.docker.com/desktop/release-notes/) · [Vite GHSA-p4f5-76q4-ffq7](https://github.com/vitejs/vite/security/advisories/GHSA-p4f5-76q4-ffq7) · [OSV](https://osv.dev) per pinned version · GitHub advisory database
- **Task runner (owner's choice, same day):** the laptop is Windows and has no `make`, so the Makefile is replaced by a `task` script in `backend/pyproject.toml` (`uv run task keys`, `uv run task eval`, `uv run task eval-live`). The same commands run in CI. PRD BR-V1/BR-V2 and ADR-0008 use the new names.

**PostgreSQL 18 and Stage 0 fixes (2026-12-23, v1.13, owner's choices in `BUILD_PLAN.md` Q2 and brick 0.4):**
- PostgreSQL 19.0 → **18.7** everywhere (laptop, CI, Phase 2 Azure), because Azure Flexible Server documents 18 and not 19 ([supported versions](https://learn.microsoft.com/azure/postgresql/flexible-server/concepts-supported-versions)). Verified on 18.7: bootstrap, pgvector 1.0.0, `uuidv7()`, migration round-trip. ADR-0005 amended.
- The Kafka healthcheck in section 12.2 now says what the code does: `nc -z` on the listener, because `apache/kafka-native` has no Kafka CLI.
- The MCP container now listens on 8100 in Compose, as sections 2.2 and 10.3 already said (the F1 code used 8001).

**Coverage check (2026-12-24, v1.14, each decided by the owner, asked one at a time):** the owner asked whether authentication, authorization, security, bot protection, edge cases, payment, performance, testing, CI/CD, monitoring and rollback are all covered. Eight gaps were found and decided:
- **Phase 1:** a failed-login limit per IP and forgot-password limits (PRD BR-A5, F20; section 7); a common-password check, with the 10-character minimum kept as a known limit against NIST's 15 (PRD BR-A1; section 12.3); a page-load target measured once in M5 (section 9).
- **Phase 2:** Turnstile, rollback, Azure Monitor with one alert, and HSTS (section 12.5).
- **Docs only:** payments are a non-goal (PRD 3.2).
- **Effects:** no new table, index or endpoint; DB_DESIGN is unchanged. ADR-0006 is amended, because Azure's managed OpenTelemetry agent accepts only gRPC. The extra hours are not estimated yet.

## 18. Sources (read 2026-12-15)
- **Registries:**
  - https://pypi.org/pypi/<package>/json
  - https://registry.npmjs.org/<package>
  - https://nodejs.org/dist/index.json
  - https://hub.docker.com/v2/repositories/<repo>/tags
  - https://endoflife.date/api/<product>.json
- **Web framework:**
  - FastAPI SSE: https://fastapi.tiangolo.com/tutorial/server-sent-events/
  - FastAPI JWT/Argon2: https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/
  - PyJWT algorithms: https://pyjwt.readthedocs.io/en/stable/algorithms.html
- **Database and storage:**
  - LangGraph Postgres checkpointer: https://pypi.org/project/langgraph-checkpoint-postgres/
  - PostgreSQL 18 (uuidv7): https://www.postgresql.org/docs/18/release-18.html
  - Cloudflare R2 + boto3: https://developers.cloudflare.com/r2/examples/aws/boto3/
- **AI and MCP:**
  - MCP Python SDK ASGI: https://py.sdk.modelcontextprotocol.io/run/asgi/
  - langchain-mcp-adapters (archived): https://github.com/langchain-ai/langchain-mcp-adapters
  - Gemini embeddings in LangChain: https://docs.langchain.com/oss/python/integrations/text_embedding/google_generative_ai
  - Gemini rate limits: https://aistudio.google.com/docs/rate-limits
  - LangSmith usage and retention: https://docs.langchain.com/langsmith/usage-and-billing
  - LangSmith evaluation: https://docs.langchain.com/langsmith/evaluation-concepts
- **Kafka and events:**
  - aiokafka: https://github.com/aio-libs/aiokafka/blob/master/CHANGES.rst
  - aiokafka Kafka 4 issue: https://github.com/aio-libs/aiokafka/issues/1085
  - KIP-896: https://cwiki.apache.org/confluence/display/KAFKA/KIP-896%3A+Remove+old+client+protocol+API+versions+in+Kafka+4.0
  - confluent-kafka changelog: https://github.com/confluentinc/confluent-kafka-python/blob/master/CHANGELOG.md
  - CloudEvents Kafka binding: https://github.com/cloudevents/spec/blob/main/cloudevents/bindings/kafka-protocol-binding.md
  - CloudEvents primer (versioning): https://github.com/cloudevents/spec/blob/main/cloudevents/primer.md
- **Observability and containers:**
  - OpenTelemetry/Grafana survey: https://grafana.com/blog/observability-survey-OSS-open-standards-2026
  - Jaeger: https://www.jaegertracing.io/docs/latest/getting-started/
  - uv in Docker: https://docs.astral.sh/uv/guides/integration/docker/
  - Docker best practices: https://docs.docker.com/build/building/best-practices/
  - Compose startup order: https://docs.docker.com/compose/how-tos/startup-order/
- **Security and supply chain:**
  - RFC 8725: https://www.rfc-editor.org/rfc/rfc8725
  - GitHub security for public repos: https://docs.github.com/en/get-started/learning-about-github/about-github-advanced-security
  - Trivy advisory: https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23
  - Dependabot uv: https://github.blog/changelog/2025-12-16-dependabot-security-updates-now-support-uv/
- **Infrastructure as code:**
  - Terraform licence: https://lwn.net/Articles/942346 · OpenTofu: https://opentofu.org/blog/opentofu-announces-fork-of-terraform/
- **Standards:**
  - C4 model: https://c4model.com
  - RFC 9457: https://www.rfc-editor.org/rfc/rfc9457
  - OWASP LLM Top 10: https://genai.owasp.org/llm-top-10/
