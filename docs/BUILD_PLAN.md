# Money Coach: Build Plan, brick by brick (scratch → local v1.0 → Azure)

**v2.1 · 2026-12-24** · Plan only. Nothing here is built until the owner says go, one brick at a time.
v2 replaces v1's milestone summary with: a bottleneck check (section 2), the layer order (section 3), and every brick in build order (sections 5–8). The deploy part and the decisions of v1 are kept (sections 9–11). v2.1 adds the eight decisions of the 2026-12-24 coverage check to bricks 1.4, 1.5, 1.6, 5.3 and 5.4 and to Phase 2 (Q11–Q18).

| | |
|---|---|
| Sources (in this order) | `PRD.md` v1.14 · `ARCHITECTURE.md` v1.14 · `DB_DESIGN.md` v1.12 · ADRs 0001–0012 · `GAPS.md` §6 · the code in this folder · Stitch project `13412987854438982072` |
| Skills used | `money-coach-architecture` (design + review), `claude-code-ui-ux-skill` (screen map, UX gate), `design-postgres-tables` (schema brick) |
| Rule | **The docs win.** This plan orders the work. Where it changes an order or adds a brick, the reason and the owner's decision are given (section 11) |

---

## 1. Where the project stands (checked 2026-12-23)

**Done (F1):** Docker Compose with 7 healthy services (postgres pgvector 1.0.0-pg18 since Stage 0, redis 8.12.2, kafka-native 4.4.0, jaeger 2.23.0, api, worker, mcp); `db/bootstrap.sql` (6 roles, `ext` + `ops` schemas, pgvector); Alembic `0001_schemas` (6 schemas, verified up/down); FastAPI shell (`/health`, RFC 9457 errors, structlog, request ID); worker heartbeat; MCP Starlette `/health`; Kafka smoke test (ADR-0004); React shell (router, store, `baseApi`, protected/admin routes, error boundary, 404/403, login placeholder); non-root multi-stage Dockerfile.

**Not done:** no tables beyond schemas, no git commit, no GitHub repo, no CI, no `docs/explain/F1.md`.

**Design:** all 25 approved Stitch pages exist (S1–S20; Stitch MCP `list_screens`, 2026-12-23; IDs in section 7).

---

## 2. Bottleneck check (done before planning)

Each item was checked in the docs or the code. The solution is built into the brick order in sections 5–8.

| # | Bottleneck | Evidence | Solution (brick) |
|---|---|---|---|
| B1 | Schema plan conflict: DB_DESIGN puts every table in one early migration; the F1 code says "tables arrive one feature at a time" | DB_DESIGN §4 heading "Alembic migration 0001"; `0001_schemas.py` docstring | Owner chose (Q6): **whole schema first** → Brick 1.1 |
| B2 | Forward references: `transactions` → `import_jobs` (FK); category archive ends a budget (BR-T10); merge moves `user_rules` + merchant cache (BR-T8); `notifications` → `alerts` (FK) | DB_DESIGN §4 lines `transactions_import_job_fkey`, `notifications_alert_fkey`; PRD BR-T8, BR-T10 | Solved by B1: every table exists before any feature, so no feature rewrites an earlier one |
| B3 | The LLM gateway has no feature and no hours, but F9 "Explain my month" (M2) and the F7 categoriser (M3) call it, and it must mask in every mode; full masking is F14 (M4) | ARCH 10.1 ("in every mode"); PRD F9, BR-I6, BR-SG2 | Brick 2.8: gateway in **fake mode** with quotas, usage record and basic masking, before F9. F14 completes masking |
| B4 | The circuit breaker guards Frankfurter, used from F5 (M2), but is listed as unestimated | ARCH 10.1 ("`frankfurter`"); ARCH 17 (+1.5 h not in total) | Inside Brick 2.6 (F5b), owner hand-writes it |
| B5 | Owner's hand-written F5 CRUD is "the pattern Claude copies", but F3 and F4 (Claude) come first in the PRD | PRD 15.1 M2 order vs 15.2 | Owner chose (Q8): **F5a first** (Brick 2.2), then F3, F4, then F5b. Same logic for the screen: owner's hand-written S6 (F6) comes before the other screens of M2 |
| B6 | Writes add outbox rows from F5, but the relay exists only from F7 | PRD MM5, MM5a | Not a blocker: rows wait in `ops.outbox` and are published when the relay starts (Brick 3.2). The dashboard cache uses the data version only |
| B7 | Delete account (F3) must clean tables and jobs that later features use | PRD BR-S2–S4; ARCH 11 | Brick 2.4 builds the one-transaction delete (all tables exist after B1). The retried clean-up scheduler comes with the worker (Brick 3.2). The delete test runs as `mc_owner` (DB_DESIGN §13) |
| B8 | Every screen needs the shell (sidebar, bell, account menu), tokens, toasts, skeletons and the 3D pictures | Stitch pages; skill §3, §4 | Brick 1.5: frontend foundation before the first screen |
| B9 | An admin lands on S15 (BR-A10), built only in F16 | PRD BR-A10, 15.1 | Brick 1.6: admin layout with a placeholder page until Brick 5.1 |
| B10 | Admin "disable" (F16) is needed to test BR-A7 in F2 | PRD F2 acceptance | F2 tests flip `is_active` through the test fixture; the admin endpoint arrives in Brick 5.1 |
| B11 | LangGraph checkpoint tables are created by `setup()`, outside Alembic | DB_DESIGN §11 | Run `setup()` + grants in Brick 4.4 (F12), when langgraph is installed |
| B12 | The semantic cache (BR-R9) and one rewrite (BR-R8) are graph steps, not search steps | ARCH 10.4 | `search_docs` returns a `weak` flag in Brick 4.2; the rewrite and the cache are built in the graph (Brick 4.5) |
| B13 | Outside facts: Gemini free limits unknown; R2 may want a card; SQL never run; PG 19 vs Azure 18; aiokafka, langchain[mcp] and other **Unverified** items | PRD R2, R3; ARCH 3.2, 17; DB_DESIGN status line | A spike or check right before the brick that needs it (section 8); fake and recorded LLM modes keep work moving; PG 18 in Stage 0 |
| B14 | Laptop RAM (9.8 GB, Docker 3 GB) | ARCH 12.1; F1 measurement ~550 MB idle | `docker stats` at every milestone end; stop Jaeger or Kafka when not needed (ARCH 12.4) |
| B15 | Owner is new to Python (PRD R6) | PRD R6 | Hand-written bricks are placed after a pattern exists; each brick ends with the learning loop (section 3.2) |

---

## 3. How every brick is built

### 3.1 Layer order (owner chose Q7: backend first)
```
 Database (once, Brick 1.1)  ─▶  for each feature:
   1. repository (SQL: ORM for CRUD, raw SQL files for heavy queries)
   2. service (business rules, BR codes in docstrings)
   3. router + API tests (one test per PRD acceptance line, cross-user 404 test)
   4. events / consumers (if the feature has them)
   5. regenerate TypeScript hooks from /openapi.json (@rtk-query/codegen-openapi)
   6. React screen from its approved Stitch page (section 7) + its fixes
   7. browser check: the PRD journey (J1–J10) step it serves, 1440 px and 375 px, keyboard
```
**Why backend first:** the screen's types are generated from the API (ARCH 3.3), so the API must exist first; the rules are proven by tests before a screen can hide them.

### 3.2 Learning loop (PRD 15.2) and definition of done
- Before: 5-minute brief. Build: Claude writes boilerplate, the owner writes the **marked** core. After: 15–20 minute explanation → owner writes `docs/explain/F<n>.md` → owner makes one hand change.
- Done = PRD acceptance tests pass · ruff + mypy strict + pytest + frontend typecheck green locally and in CI · RLS/cross-user test for every new endpoint · screen matches its Stitch page with empty/loading/error states · trace ID in logs, no amounts/descriptions/tokens in logs or spans · one feature branch per brick, merged into `dev` by a pull request (CLAUDE.md); every commit and push only with the owner's yes.

---

## 4. The growth path at a glance

| After | The app can… | Bricks |
|---|---|---|
| Stage 0 | run on PG 18, live in a public repo with CI | 0.1–0.7 |
| **M1** | sign up, log in (user and admin), stay logged in, show a trace in Jaeger; every table exists and isolation is proven | 1.1–1.7 |
| **M2** | onboard, keep a money sheet, add entries in two currencies, browse thousands of rows, load sample data, see a cached dashboard with a (fake) AI explanation | 2.1–2.10 |
| **M3** | import a bank CSV in the background, auto-categorise it, fire budget alerts, export files; survive crashes and poison messages | 3.1–3.5 |
| **M4** | answer money questions with correct numbers and cited guides, plan budgets with a confirm click, refuse investment advice, prove it with evals | 4.1–4.7 |
| **M5 / v1.0** | admin console, full CI, forgot password, reviewed, documented, demo video | 5.1–5.4 |
| **Phase 2** | run on Azure on demand with one deploy and one destroy | P2.0–P2.11 |

---

## 5. Phase 1, brick by brick

`[You]` = the owner hand-writes it. `[Claude]` = Claude writes it, the owner reviews. Hours are the PRD's unless marked *estimate*.

### Stage 0 — Ground (≈ 1.5 h)
| Brick | What | Done when |
|---|---|---|
| 0.1 | `[You]` `docs/explain/F1.md` + one hand change in F1 | File exists |
| 0.2 | `[Claude]` Compose + CI image → `pgvector/pgvector:1.0.0-pg18` (Q2); drop only the pg volume; bootstrap → `upgrade head` → `downgrade base` → `upgrade head` | Round-trip passes on 18; `SELECT uuidv7()` works |
| 0.3 | `[Claude]` Fix drift: MCP port 8100 in compose (ARCH 2.2, 10.3); `.gitignore` adds `*.tfstate*`, `.terraform/` (ADR-0010); update the `0001` docstring to "whole schema in 0002" (Q6) | Stack healthy |
| 0.4 | `[Claude]` Doc updates, each shown first: ADR-0005, ARCH 3.1, DB_DESIGN engine line (PG 18); ARCH 12.2 Kafka healthcheck (`nc -z`) | Owner OK |
| 0.5 | First commit on `main` (owner's OK; done: `6193ffe`) | `git log` has 1 commit |
| 0.6 | `[You + Claude]` Public repo **`velvj/money-coach-ai`** (owner's repo, 2026-12-23): push protection, CodeQL default setup, Dependabot (`uv`, `npm`, `github-actions`, `docker`) (ADR-0009); push `main`, create and push `dev`; branch protection on `main` and `dev` (PR + green CI required, no force-push) — every push with the owner's yes | A fake key in the GitHub secret format is blocked on push; `main` and `dev` exist on GitHub |
| 0.7 | `[Claude]` Minimal CI: least-privilege permissions, SHA-pinned actions; ruff → mypy → pytest with Postgres 18 + Redis service containers (bootstrap via `psql -v … -f db/bootstrap.sql`); frontend `npm ci` → typecheck → build | First green run |

### M1 — Foundation (database → platform → auth → shell)
| Brick | Layer | What | Done when |
|---|---|---|---|
| **1.1 Whole schema** (≈ 5.5 h, the DB items in PRD 15.1) | DB | `[Claude]` Migration `0002_core_schema` as `mc_owner`, exactly DB_DESIGN §4–§6: 29 tables in FK order — `auth` (users + `users_guard` trigger, refresh_tokens, deleted_users) → `money` (data_versions, templates, categories, import_jobs, export_jobs, transactions, deleted_fingerprints, user_rules, merchant_category_cache, fx_rates, budgets, alerts, notifications) → `ai` (chat_threads, chat_messages, user_memories, knowledge_docs, doc_chunks, merchant_embeddings, eval_runs, llm_usage, guardrail_events) → `ops` (outbox, processed_messages, dead_letters, audit_log); RLS ENABLE + FORCE + policies; `app.current_user_id()`, `app.is_admin()`, `auth_api.login_lookup/refresh_lookup`, `admin_api.user_overview`; grants per role (§6.1–6.2); role timeouts; SQLAlchemy models with the naming convention | Every DB_DESIGN §13 test passes: RLS isolation on all 18 RLS tables (and fail-closed without `app.user_id`), catalog check (ENABLE + FORCE + ≥ 1 policy), composite FK, role limits, CHECKs, FK-index check, migration round-trip. **`[You]` read and explain one policy and one composite FK** |
| 1.2 Platform core (≈ 2 h *estimate*) | Backend | `[Claude]` `core/db.py`: one session per request that sets `app.user_id` / `app.role` inside the transaction; cursor helper (opaque base64, page size + 1 row, LR1–LR3); `If-Match` helper (428/412/404, D8); idempotency-key helper (Redis `idem:`); `outbox.write()` helper enforcing the MM5 order (data → outbox → version bump last); RFC 9457 problem types list; test fixtures (test DB, users A and B, `as_user()`) | Unit tests for each helper; a sample query under RLS returns only user A's rows |
| 1.3 Tracing + logs (F18 part 1, 2 h) | Backend | `[Claude]` OpenTelemetry → Jaeger (FastAPI, psycopg, redis, httpx); structlog redaction; SQLAlchemy `hide_parameters=True`; `request_id` = trace ID | A request's trace ID is the same in the log line and in Jaeger; check async psycopg spans (ARCH 3.2 Unverified) |
| 1.4 Auth backend (F2, 4 h + JWT keys) | Backend | `uv run task keys` (Ed25519 per token type, ADR-0008) `[Claude]`; `core/security.py` (pwdlib Argon2, PyJWT EdDSA, `aud`/`typ`) `[Claude]`; **JWT issue/verify + refresh rotation with reuse detection `[You]`**; `core/deps.py` (`get_current_user` + Redis 60 s active flag → 403 `account-disabled`, `require_user`, `require_admin`) and `core/ratelimit.py` (login per email + IP **and per IP**, sign-up per IP) `[Claude]`; common-password check with a list file in the repo (pick a public list and check its licence first) `[Claude]`; endpoints signup, login, refresh (CSRF header, `FOR NO KEY UPDATE` + atomic `UPDATE … RETURNING`, ARCH 11), logout (blacklist), `POST /auth/password` | All PRD F2 acceptance tests (incl. 6th try → 429, 21st failed login from one IP → 429, common password refused, reuse → family revoked, disabled: wrong pw → generic, right pw → 403, refresh → 403) |
| 1.5 Frontend foundation (≈ 3 h *estimate*) | Frontend | `[Claude]` Pull the approved pages with the Stitch MCP (`get_screen`) into `D:\CODE\money-coach-screens\`; download each approved 3D picture once (the newer pages use private Stitch image URLs) → 512 px WebP in `frontend/src/assets/3d/`; Tailwind tokens (Navy & Coral, Plus Jakarta Sans + Inter, 12 px corners, 52/44 px controls); `AppLayout` (sidebar, bell slot, account menu with Log out), `AdminLayout`; S20 shared states (toasts with `aria-live`, skeletons, 404, 403, error page with `request_id` + SR4 help line, session-expired, disabled-account); `formatINR` (Indian grouping, true minus `−₹`, SR1/SR2) with unit tests; codegen script; `baseApi` re-auth (one shared refresh, Web Locks + BroadcastChannel); lazy routes, so each page's code loads when it is opened (Q18) | 404/403/error pages match their Stitch pages at 1440 and 375 px; Vitest for `formatINR` and re-auth |
| 1.6 Auth screens (F2) | Frontend | `[Claude]` S1 Sign up (incl. "too common" password message), S2 Log in (rate-limit, disabled message; user → onboarding/return page; admin → `/admin/users` placeholder, BR-A10, fix §7.2) | J1 sign-up step and J7 silent refresh work in the browser |
| 1.7 Ops + seed 1 (F18 part 2, F17 step 1) | Backend | `[Claude]` `/ready` (Postgres, Redis, Kafka, outbox backlog); `cli.py create-admin` (BR-A9); `seed` step 1 (admin + test users, fixed UUIDs) | **M1 done:** log in as a seeded user and as admin; `/ready` green; trace in Jaeger. `docker stats` recorded |

### M2 — Core money app (owner's patterns first)
| Brick | Layer | What | Done when |
|---|---|---|---|
| 2.1 Seed for the pattern | Backend | `[Claude]` Seed an **onboarded** test user with a copied Salaried template (fixed UUIDs) — so transactions can be built before onboarding (Q8); seed step 2a: the 3 default templates with `kind`; `extract_merchant()` (MM4) + fingerprint function as pure, unit-tested helpers (30+ samples) | Helper tests pass |
| **2.2 F5a CRUD** (part of F5 + hand-writing time) | Backend | **`[You]` line by line:** `POST /transactions`, `PATCH` and `DELETE /transactions/{id}` (ARCH 8 has no "get one": list rows carry every field) in the **base currency only** (`fx_rate = 1`, `fx_rate_date = txn_date`, DB_DESIGN §9), using the 2.1 merchant-key and fingerprint helpers (`fingerprint` is NOT NULL), router → service → repository; MM1 type ↔ group check; no future date (MM3); amount > 0; `If-Match`; MM5 write order through `outbox.write()` | Tests: create/edit/delete, cross-user 404, 428/412, future date 422, wrong group 422, one outbox row + version bump per write. **This is the backend pattern** |
| 2.3 F6 list + owner's screen (1.5 h + hand-writing time) | Backend → Frontend | `[Claude]` `GET /transactions` (date desc, id desc, 50 + 1, filters: date, category, type, source incl. sample, amount, text, `import_job_id`), `POST /transactions/bulk` (≤ 100, versions, one event), `POST /rules`. **`[You]` line by line: S6 Transactions screen** (filters with chips, "Load more", row edit, bulk, Undo toast BR-C10, "always use" prompt). **This is the frontend pattern** | 5,000 seeded rows: stable paging with an insert between pages; S6 fix §7.2 applied |
| 2.4 F3 Onboarding + settings (2 h) | Backend → Frontend | `[Claude, copying 2.2/2.3]` `POST /me/onboarding` (once; 409 after), `GET/PATCH /me` (`has_transactions`, no base currency), 409 `onboarding-required` guard, `GET /me/quotas`, `DELETE /me` (password, one transaction per ARCH 11; Redis tombstone; after-commit clean-up once); S4 Onboarding, S14 Settings (password, display currency, friendly time zones, delete flow; memories list waits for 4.5, export link waits for 3.5) | PRD F3 acceptance; delete test as `mc_owner` finds no leftover row except the documented ones |
| 2.5 F4 Templates (4 h) | Backend → Frontend | `[Claude]` `GET /templates/defaults` (A–Z, `kind`), `GET/PATCH /template`, categories create / rename / delete (409 in use) / archive (ends budget from this month: a NULL-amount budget version, BR-T10) / restore (409 rules) / merge (same group, moves rows, rules, cache, budget per BR-T8); field limits (BR-T11), name limits (BR-T13), LR4 order; S12 Template editor (+ Undo toast on archive) | PRD F4 acceptance; S12 fixes §7.2; moving a category with Up/Down changes S6's filter order |
| 2.6 F5b FX + duplicates (rest of F5, 3 h + breaker 1.5 h) | Backend → Frontend | `[Claude]` Frankfurter client; `fx_rates` + Redis `fx:today` cache-aside (BR-C3); nearest earlier rate with coverage marker (BR-C2); `rate_pending` (BR-C4); `GET /fx/preview`; fingerprint + occurrence number + `possible-duplicate` 409 + `confirm_duplicate` (BR-C8, BR-I4); **circuit breaker in Redis `[You]`** (ARCH 10.1, ~40 lines); S7 Add/Edit modal (currency, converted preview, duplicate warning, pending badge) | PRD F5 acceptance: Saturday $20 uses Friday's rate; outage → `rate_pending`; breaker tests from ARCH 13 |
| 2.7 Redis-down rules | Backend | `[Claude]` ARCH 12 "Redis down": skip caches; login/sign-up/imports/exports/AI → 503; active/tombstone/logout checks fall back to Postgres | Test with Redis stopped |
| 2.8 LLM gateway, fake mode (≈ 2 h *estimate*, B3) | Backend | `[Claude]` `llm/gateway.py` steps 1–5 (ARCH 10.1): global cap per model per Pacific day with 70/80/90/100 % tiers, per-user quotas, basic PII masking (BR-SG2 patterns), mode switch (`fake` now; `recorded` and `live` in 4.1), single writer of `llm_usage`; versioned `prompts/` | Fake-mode tests: masking applied, usage row written with `model = fake`, cap tiers refuse in the right order |
| 2.9 F9 Dashboard + Explain (3 h) | Backend → Frontend | `[Claude]` raw SQL totals (MM2) in base currency, display currency per date (BR-C5), FX coverage + graceful fallback; **Redis cache-aside keyed by data version + invalidation `[You]`** (BR-D2); `POST /dashboard/explain` through the gateway (fake answer; 10/day; cached per version; base currency only); S5 Dashboard (budget bars added in 3.4) | PRD F9 acceptance: second load is a cache hit in the logs; a new entry changes totals at once; explanation numbers equal the cards |
| 2.10 F17 Sample data (1.5 h) | Backend → Frontend | `[Claude]` seed step 2: 3 personas × 6 months with true categories (INR + some USD, fixed dates for evals); `POST /me/sample-data` (persona by kind, 409 if any rows, 422 for custom, month shift, `FOR UPDATE` on data_versions, one transaction); S5 empty-month actions (fix §7.2) | **M2 done:** journey J1 + J2 in under 3 minutes with sample data (goal G1); `docker stats` recorded |

### M3 — Async pipeline (events platform → import → alerts → export)
| Brick | Layer | What | Done when |
|---|---|---|---|
| 3.1 Storage (spike 0.5 h) | Backend | `[Claude]` Check R2 activates without a card (PRD R3) and aioboto3 `endpoint_url` (ARCH 3.2). `Storage` interface: `local.py` (HMAC links, `GET /files/{key}`) + `r2.py` (pre-signed); keys under `users/{user_id}/` | Upload, signed download, expiry, prefix delete work on the chosen backend |
| 3.2 Event platform (part of F7 + 1.5 h contracts) | Backend | `[Claude]` EventBus + Kafka producer; CloudEvents binary headers, `traceparent` stored in `outbox.headers`; Pydantic event models → JSON Schemas in `schemas/` + contract tests (ADR-0007); worker start order: create topics (3 partitions, DLQ 5 d retention, 1 d segments) → consumers → relay. **`[You]` the outbox relay (advisory lock, no row locks during produce), the consumer base (earliest, manual commit, `processed_messages` in the same transaction, tombstone check every attempt, 3 retries with full jitter) and the DLQ path (`<topic>.dlq` + `dead_letters` row + job `failed`, reason codes only)**. Scheduler runner (advisory lock, `mc_jobs`): outbox/processed/dead-letter clean-up, `rate_pending` retry (15 min), expired refresh tokens, deleted-account clean-up (from 2.4), 30-minute re-queue | The M2 outbox backlog publishes on first start; an event published before a consumer group existed is still processed; a malformed message reaches the DLQ; one trace spans api → outbox → Kafka → worker |
| 3.3 F7 Import (11 h total with 3.2) | Backend → Frontend | `[Claude]` `POST /imports` (type/size/rows/daily limit, SHA-256, file to storage, job + outbox in one transaction, 202); import consumer: parse (BR-I1), validate row by row (BR-I5), fingerprints vs existing and deleted, FX per date, refund detection (BR-I7), categoriser rules → keywords → gateway (fake) → Uncategorised (BR-I6, BR-I10), one transaction per job (BR-I13), `max_poll_interval_ms` 15 min; recategorise topic; error report with formula escaping (BR-E5); `GET /imports`, `/{id}`, `/errors`, `sample.csv`; S8 Import (polls 3 s; fixes §7.2); S6 import chip + "Review Uncategorised" | PRD F7 acceptance incl. kill-api-after-upload, same file twice, overlap skipped, DLQ → `failed`, 1,000 rows < 30 s in fake mode |
| 3.4 F10 Budgets + alerts (4 h) | Backend → Frontend | `[Claude]` `GET/PUT /budgets` (current month only, versions, MM5 event `source = budget`); `budget-alerts` consumer (one transaction: alert `ON CONFLICT DO NOTHING` + notification + processed row; current month only); `GET /notifications`, `POST /notifications/read`; S9 Budgets (LR4 order, fixes §7.2), S10 bell panel (30 s poll, 99+), S5 budget bars | PRD F10 acceptance (₹5,000 Food: one warning, one exceeded, no re-fire, old imports no alerts, past month bar unchanged) |
| 3.5 F8 Export (2 h) | Backend → Frontend | `[Claude]` `POST /exports` (202, 5/day), export consumer (CSV per BR-E2, BR-E5), `POST /exports/{id}/link` (15 min), 24 h expiry scheduler; S13 Exports, S6 Export button (date range only), S14 export link | **M3 done:** J3, J4, J6 in the browser; crash-recovery and DLQ demos; `docker stats` with Kafka busy |

### M4 — AI layer (checks → search → tools → coach → guards → evals)
| Brick | Layer | What | Done when |
|---|---|---|---|
| 4.1 Live + recorded LLM (≈ 1.5 h *estimate*) | Backend | `[You]` read live free-tier limits for the 3 models in AI Studio; set caps below them (PRD R2). `[Claude]` gateway `live` mode (LangChain Gemini, timeout, retries with jitter, breaker per model) and `recorded` mode (hash of model + masked messages + params; miss = error); LangSmith client with `anonymizer` = mask, tracing only in live mode; workspace extended retention off | One live call recorded and replayed; usage rows show real vs `recorded:<model>` |
| 4.2 F11 RAG (6 h) | Backend | Spike: `gemini-embedding-001` at 768 dims through LangChain; fastembed reranker RAM/speed inside mcp's 384 MB (ARCH 17 Unverified). `[Claude]` `documents.uploaded` → doc-ingest consumer (chunk by heading, embed, swap chunks in one transaction, BR-R6); seed step 3 (guides written for the project); `merchant-embed` consumer + hourly catch-up (MM7 "paused" ≠ error). **`[You]` the hybrid search SQL (keyword top-k + vector top-k + RRF), for documents and for transactions at merchant level, user-filtered in both halves**. Reranker (BR-R7); `weak` flag on best vector similarity (BR-R5); `evals/retrieval.yaml` + baseline | Education hit@3 ≥ 80 %; reranker numbers next to plain hybrid; user A never gets user B's rows |
| 4.3 F13 MCP server (3.5 h) | Backend | `[Claude]` `mcp` 2.3.0 `streamable_http_app()` on `mcp:8100` with `allowed_hosts`; Ed25519 user-context JWT (5 min, `aud=mcp`); 8 tools (BR-M1) as `mc_mcp`, typed, with `pending_count`; `set_budget` with the single-use confirmation token (BR-M3); check what `langchain[mcp]` installs (ARCH 3.2 Unverified) | PRD F13 acceptance (another user's ID in arguments is ignored; reused/edited token rejected; expired context rejected); works at `http://mcp:8100` in Compose |
| 4.4 F12 Coach core (part of 5 h) | Backend → Frontend | `[Claude]` `AsyncPostgresSaver.setup()` + checkpoint grants (B11); threads + messages endpoints (paged, titles BR-G4, soft delete + purge scheduler); `coach:busy` lock (409); 120 s deadline; SSE (`token`, `sources`, `error`, `done`); **`[You]` the router (structured reply: agent, difficulty, general)**; spending analyst, budget planner, knowledge agent with MCP tools, 8-step limit, tool errors as messages; S11 Coach (`useChatStream` fetch reader, thread list, 20 messages per load) | Questions route to the right agent and tool; answer streams; disconnect cancels the call; two sends → one 409 |
| 4.5 F12 Coach complete (rest of 5 h + feedback 1 h) | Backend → Frontend | `[Claude]` confirm card: api creates the token after `propose_budget`, SSE `confirm`, `POST /coach/threads/{id}/confirm` → MCP `set_budget` (BR-G2, BR-M3); memories: `propose_memory` → amount check → SSE `memory` → `POST /me/memories` (BR-G11) + S14 list; long-chat summary (BR-G8); model routing + one fallback (BR-G10); one rewrite on weak search (BR-R8); semantic cache with the word allow-list (BR-R9); 👍/👎 → LangSmith with `extend_trace_retention=False` (BR-G12); S11 fixes §7.2 | PRD F12 acceptance incl. the 40-message chat, "remembered only after the click", "`set_budget` never runs without the click" |
| 4.6 F14 Guardrails (3 h) | Backend | `[Claude]` input guard (traps → SEBI-adviser refusal, BR-SG1), untrusted-data wrapping (BR-SG3), full masking patterns (BR-SG2), securities + advice-phrase lists, **sentence-by-sentence output guard with `replace` `[You]` writes one guardrail** (BR-SG4), `guardrail_events` | 100 % traps refused; "You spent ₹4,200 at SWIGGY" passes; "Swiggy shares are a good buy" is replaced; masked text in logs and traces |
| 4.7 F15 Evals (3 h + 1.5 h retrieval) | Backend + CI | `[Claude]` golden set of 20 (**`[You]` design 5**), categorisation set (seeded true categories), retrieval set; frozen clock (`EVAL_TODAY`), fixed UUIDs, numbered category names; `uv run task eval` (recorded) and `eval-live` (LangSmith experiment, routed vs all-strong); `eval_runs` rows; recordings committed; CI eval job | **M4 done:** all F15 thresholds pass; CI goes red when a trap stops being refused; J5 in the browser |

### M5 — Admin, CI, ship
| Brick | Layer | What | Done when |
|---|---|---|---|
| 5.1 F16 Admin (2 h) | Backend → Frontend | `[Claude]` admin endpoints (ARCH 8 Admin row) through `admin_api` functions and admin response schemas with no money data (BR-AD1); disable/enable clears `user:active`; `audit_log` writes; S15–S19 (UTC headers SR3, skeletons SR5, searches), admin account menu "Change password" dialog (BR-A10); S2 admin route goes to S15 | PRD F16 acceptance: user → 403 on every admin API; disabled within 60 s; no amounts, descriptions or chat text in any admin response |
| 5.2 F19 Full CI (2 h + 2 h security) | CI | `[Claude]` integration job (Postgres, Redis, Kafka service containers), recorded evals, frontend lint + Vitest + msw, migration round-trip, RLS catalog check, image build → Trivy (SHA-pinned action, digest-pinned image), pip-audit, `npm audit --omit=dev` | All jobs green; `grep` finds every third-party action pinned to a 40-char SHA |
| 5.3 F20 Forgot/reset (P1, 0.5 h) | Backend → Frontend | `[Claude]` `POST /auth/forgot`, `/auth/reset` (15 min single-use, link in server log); limits of 3 per email and 10 per IP each hour; common-password check; S3 | J10; first to cut if behind |
| 5.4 Ship (10 h review + ≈ 4 h) | All | Full review against PRD (fresh reviewer), NFR measurement (p95 targets, first coach sentence < 3 s, **page load with Lighthouse on the built app: LCP ≤ 2.5 s**), accessibility pass, README (diagram, eval table, decisions), 3–5 minute demo video, tag `v1.0` | Owner can explain every feature in 2 minutes (PRD 14) |

**Cut order if behind (PRD 15.1):** F20 → knowledge-library upload UI → DLQ retry button → merge budget-alerts into the import worker → MCP as plain functions. **Never cut:** auth, ownership, Kafka import + outbox + DLQ, cache invalidation, hybrid search, guardrails, evals.

### 5.5 Hours
| Part | Hours |
|---|---|
| PRD total (73.5 h features + 9.5 h gap review + 5.5 h database) | ≈ 88.5 |
| Breaker + feedback (ARCH 17, not in the PRD total) | ≈ 2.5 |
| New bricks from the bottleneck check (1.2, 1.5, 2.7, 2.8, 4.1) — *estimate* | ≈ 9 |
| v1.5/v1.6 AI items never estimated (BR-R7–R9, BR-G8, BR-G10, BR-G11) — *estimate* | ≈ 8–12 |
| Stage 0 + ship extras | ≈ 5.5 |
| **Phase 1 total** | **≈ 115–120 h ≈ 7–8 weeks at 4 h/day** |

---

## 6. Dependency map (why this order)
```
Stage 0 ─▶ 1.1 schema ─▶ 1.2 platform ─▶ 1.3 tracing ─▶ 1.4 auth ─▶ 1.5 shell ─▶ 1.6 auth screens ─▶ 1.7
  ─▶ 2.1 seed ─▶ 2.2 F5a [You] ─▶ 2.3 F6 [You screen] ─▶ 2.4 F3 ─▶ 2.5 F4 ─▶ 2.6 F5b ─▶ 2.7 ─▶ 2.8 gateway ─▶ 2.9 F9 ─▶ 2.10 F17
  ─▶ 3.1 storage ─▶ 3.2 events [You] ─▶ 3.3 F7 ─▶ 3.4 F10 ─▶ 3.5 F8
  ─▶ 4.1 live LLM ─▶ 4.2 F11 ─▶ 4.3 F13 ─▶ 4.4 F12 core ─▶ 4.5 F12 rest ─▶ 4.6 F14 ─▶ 4.7 F15
  ─▶ 5.1 F16 ─▶ 5.2 F19 ─▶ 5.3 F20 ─▶ 5.4 ship ─▶ Phase 2
```
- Auth before everything: every money endpoint needs the user ID for RLS.
- Transactions before dashboard, budgets and import: they are the data the others read.
- Event platform before import, alerts, export and RAG ingest: all four are Kafka consumers.
- Gateway before Explain (2.9) and the categoriser (3.3); live mode before RAG (4.1 → 4.2).
- Search and tools before the coach (4.2, 4.3 → 4.4); guards after the coach's stream exists (4.6), evals last because they score everything (4.7).

---

## 7. Screens: Stitch → React

### 7.1 Final Stitch pages (checked 2026-12-23) and the brick that builds them
| Screen | Final page (ID prefix) | Brick | Screen | Final page | Brick |
|---|---|---|---|---|---|
| S1 Sign up | Sign up v2 `0355c7d3` | 1.6 | S11 Coach | Coach v8 `8dc8f2cd` | 4.4, 4.5 |
| S2 Log in | Log in v5 `24e2b05b` | 1.6 | S12 Template editor | v4 `041ec17c` | 2.5 |
| S3 Forgot / Reset | `dc7a4256`, `90447aaa` | 5.3 | S13 Exports | v4 `1cec58d4` | 3.5 |
| S4 Onboarding | v5 `70099a10` | 2.4 | S14 Settings | v3 `e308864b` | 2.4 (+3.5, 4.5) |
| S5 Dashboard | v6 `d2997534` | 2.9 (+2.10, 3.4) | S15 Admin users | v5 `3bac60f7` | 5.1 |
| S6 Transactions | v5 `31f3b04b` | 2.3 `[You]` | S16 Admin templates | v6 `399bbcd9` | 5.1 |
| S7 Add / Edit | v4 `472337cf` | 2.6 | S17 Knowledge library | v4 `fecaf764` | 5.1 |
| S8 Import | v5 `2d0a2665` | 3.3 | S18 Usage + evals | v4 `58a49292` | 5.1 |
| S9 Budgets | v4 `1a81630f` | 3.4 | S19 Failed jobs | v5 `96785cc1` | 5.1 |
| S10 Notifications | v4 `cd11eabe` | 3.4 | S20 Shared states | 404 `cb08899a`, 403 `9c702900`, Error `e00cd273`, Session `e58e1b26`, Sheet `3c8fa162` | 1.5 |

Each page is ported by hand into React (never pasted), wired to generated hooks, and checked against `claude-code-ui-ux-skill` `references/screens.md`.

### 7.2 Fixes applied in React (owner chose Q4: Stitch stays frozen)
| Brick | Fix | Rule |
|---|---|---|
| 1.6 / 5.1 | S2 admin → S15; admin "Change password" dialog on S15–S19 | BR-A10, J9 |
| 2.3 | S6 Source filter + column show "Sample" | BR-L2 |
| 2.4 | S14 friendly time-zone names | PRD S14 |
| 2.5 | S12 system categories first; merge refused into a system or empty target | LR4, BR-T8 |
| 2.10 | S5 empty month: Add + Import; Sample only while `has_transactions` is false and kind ≠ custom | BR-D5 |
| 3.3 | S8 real daily count in the limit state; status words Queued → Processing → Completed / Completed with errors / Failed | BR-I2, PRD S8 |
| 3.4 | S9 `−₹600`, no "On track" on a negative bar | SR2 |
| 3.5 / 5.1 | Year only when not the current year (S13, S15, S18) | SR1 |
| 4.5 | S11 real "N of 30"; memory-full not "Saved"; 👍/👎 on every live answer | BR-G5, BR-G11, BR-G12 |
| 5.1 | S16 hint text for defaults; S18 label "Recorded"; S19 newest first, "failed after 3 retries" | LR3, BR-V2, PRD 4.2 |

---

## 8. Checks right before the brick that needs them
| Before brick | Check (Unverified in the docs) | If it fails |
|---|---|---|
| every milestone | Re-read pins from PyPI / npm / Docker Hub / nodejs.org; OSV | Patch bump inside the same decision |
| 1.1 | Whole DDL on PG 18 (the SQL has never run) | Fix the DDL and DB_DESIGN together, owner's OK |
| 1.3 | Async psycopg spans | Manual spans in repositories |
| 1.4 | Licence and source of the common-password list | Pick another public list |
| 3.1 | R2 without a card; aioboto3 `endpoint_url` | Local storage (already designed) |
| 3.3 | Long import vs `max_poll_interval_ms` | Tune 15 / 10 minutes |
| 4.1 | Live Gemini limits per model | Lower caps; live evals over 2 days |
| 4.2 | Embedding model name in LangChain; reranker RAM/speed; Redis vector-set expiry | `google-genai` directly; reranker off (BR-R7 allows); TTL on the key |
| 4.3–4.5 | `langchain[mcp]` contents; graph runs nest under the parent trace; repeated feedback | Pin the last adapters release; manual child runs; client-side dedupe |

---

## 9. Phase 2 — Deploy to Azure (owner chose Q3: hybrid, demo-on-demand)

### 9.1 Target
```
 Browser ──HTTPS──▶ app.<domain>  Azure Static Web Apps (Free): React build, CDN, free TLS
     └────HTTPS──▶ api.<domain>  Azure Container Apps (Consumption, South India)
                    ├─ api     external ingress
                    ├─ mcp     internal ingress only, MCP public key only
                    └─ worker  no ingress (relay + consumers + schedulers)
                          │ VNet
        ┌─────────────────┼─────────────────────────────┐
        ▼                 ▼                             ▼
 PostgreSQL Flexible   Linux VM (B-series, managed disk):   Cloudflare R2 (or the
 Server 18, B1ms       Kafka 4.4 native + Redis 8.12,        fallback from 3.1)
 (vector allow-listed) no public ports
 External: Gemini · Frankfurter · LangSmith · Cloudflare DNS
```

### 9.2 Prices checked 2026-12-23 (INR, South India)
| Item | Price / allowance | Source |
|---|---|---|
| Linux VM B2s (2 vCPU, 4 GB) | ₹5.39/hour (≈ ₹3,934 for a full month; ≈ ₹216 for 40 demo hours) | Azure Retail Prices API |
| Container Apps Consumption | Free per month: 180,000 vCPU-s, 360,000 GiB-s, 2 M requests; then vCPU active ₹0.0022/s, idle ₹0.0003/s | [billing](https://learn.microsoft.com/azure/container-apps/billing), Retail Prices API |
| PostgreSQL Flexible B1ms | 750 h + 32 GB free for 12 months (Azure for Students) | [Students](https://azure.microsoft.com/free/students/), [free services](https://azure.microsoft.com/pricing/free-services/) |
| Static Web Apps Free | 100 GB/month, 2 custom domains, free TLS | [plans](https://learn.microsoft.com/azure/static-web-apps/plans), [quotas](https://learn.microsoft.com/azure/static-web-apps/quotas) |
| Event Hubs for Kafka (not used) | needs Standard tier or higher | [Kafka overview](https://learn.microsoft.com/azure/event-hubs/azure-event-hubs-apache-kafka-overview) |

**Verify in P2.0 (not guessed):** the Container Apps environment's own hourly charge; registry (recommendation: GitHub Container Registry, free for public images); pgvector version on Azure PG 18; whether Azure allows `BYPASSRLS` roles (`mc_owner`, `mc_jobs`, `mc_definer`, ADR-0011); Bastion cost; price per run of the availability test, and whether the managed OpenTelemetry agent is still in preview (ARCH 12.5).

### 9.3 Steps
| Step | What | Done when |
|---|---|---|
| P2.0 Spike (2 h) | Check the open facts above; `az` login; remaining credit at microsoftazuresponsorships.com (no budget alerts on Students). If `BYPASSRLS` is refused, design a fallback and ask the owner | One-page note with sources; owner OK |
| P2.1 Terraform (2 h) | `infra/` with `azurerm` + `cloudflare` (ADR-0010), local state (git-ignored), resource group in South India | `terraform plan` clean |
| P2.2 Network (1.5 h) | VNet, subnets for Container Apps and the VM; NSG: 9092/6379 only from the Container Apps subnet; no public IP on the VM (admin via `az vm run-command`) | Reachable inside, nothing from the internet |
| P2.3 PostgreSQL (2 h) | Flexible Server 18 B1ms; `azure.extensions` allows `vector`; bootstrap equivalents; `alembic upgrade head` as a Container Apps **job**; LangGraph `setup()` + grants | DB_DESIGN §13 tests pass against Azure |
| P2.4 Kafka + Redis VM (1.5 h) | Cloud-init: Docker + a compose file with kafka (+ volume init) and redis on the managed disk | Kafka smoke test passes from the VNet |
| P2.5 Images (1 h) | CI builds the image, Trivy scan, push by digest | Digest recorded |
| P2.6 Container Apps (2.5 h) | api (external), mcp (internal), worker (none); secrets as Container Apps secrets; uvicorn trusts forwarded IPs only from the environment's network (ARCH 12.5) | `/ready` green; coach streams sentence by sentence |
| P2.6a Monitoring (*hours not estimated*) | Log Analytics + Application Insights in Terraform; managed OpenTelemetry agent; gRPC exporter picked by a setting (ADR-0006 amendment); one availability test on `/ready` with an email alert (ARCH 12.5) | One trace from api to worker is visible in Application Insights; stopping the API sends the email |
| P2.7 Frontend + domain (1.5 h) | SWA Free; Cloudflare DNS `app.` + `api.` (same site for the `SameSite=Strict` cookie); CORS allow-list; CSP | Silent refresh after 15 minutes works |
| P2.7a Turnstile + HSTS (*hours not estimated*) | Turnstile on sign-up and on login after several wrong tries (set the number here), token checked by the API, CSP hosts, test keys in CI; HSTS on API and website, one day at first (ARCH 12.5) | Sign-up without a valid token is refused; both addresses send the HSTS header |
| P2.8 Storage (0.5 h) | R2 bucket (or the 3.1 fallback), private | Import, export, signed link work |
| P2.9 CD (1.5 h) | GitHub Actions with OIDC federated credentials: manual `deploy` (takes a git tag; build → scan → push → `terraform apply`) and `destroy`. **Rollback = `deploy` with the last good tag**, which reuses its recorded image digest; no database downgrade (ARCH 12.5) | One-click deploy and destroy; one rollback practised and timed |
| P2.10 Smoke + seed (1 h) | `seed` + `create-admin` as jobs; J1–J9 by hand; one live eval | Checklist done, screenshots in README |
| P2.11 Teardown (0.5 h) | Azure rows in ARCH 12.4 runbook; `terraform destroy`; Cost Management shows nothing billable left (ADR-0010) | ₹0 running cost |
| | **Total** (without P2.6a and P2.7a, not estimated yet) | **≈ 17.5 h** (*estimate*) |

**Demo routine:** `deploy` ~30 minutes before a demo, `destroy` after; data is synthetic and re-seeded.

## 10. Phase 2 — engineering extras (docs' order)
1. Playwright J1 · 2. Prometheus · 3. Sentry · 4. Testcontainers · 5. promptfoo (≈ 11 h for 1–5, PRD 13) · 6. Azure PG backup + one restore test · 7. Laptop scaling tests: nginx + 2 api copies + Locust, 3 import workers, read replica with the version check (ARCH 12.5), one at a time.

---

## 11. Decisions behind this plan (2026-12-23 and 2026-12-24, owner chose the recommended answer each time)
| # | Question | Decision |
|---|---|---|
| Q1 | Where the plan lives | `docs/BUILD_PLAN.md` |
| Q2 | PostgreSQL version | PG 18 now (laptop, CI, Azure the same) |
| Q3 | Azure shape | Hybrid, demo-on-demand (SWA + Container Apps + PG Flexible + one VM for Kafka and Redis; Terraform apply/destroy) |
| Q4 | Open screen fixes | In React; Stitch frozen |
| Q5 | Repo and CI | Public repo + minimal CI before F2, growing per brick |
| Q6 | Database order | **Whole schema first** (Brick 1.1), then features on top |
| Q7 | Layer order inside a feature | **Backend first**: repository → service → API + tests → codegen → screen |
| Q8 | M2 order | **F5a (owner's CRUD) first**, then F6 (owner's screen), F3, F4, F5b |
| Q9 | Plan file | This file, rewritten as v2 |
| Q10 | Branch flow | `feature/<brick>-<name>` from `dev` → PR (CI green, squash) → `dev`; at each milestone `dev` → PR → `main` + tag `v0.1` … `v1.0`; details in `CLAUDE.md` |
| Q11 | More sign-in limits | 20 failed logins per IP per 15 min; forgot password 3 per email and 10 per IP per hour |
| Q12 | CAPTCHA | Cloudflare Turnstile in Phase 2 |
| Q13 | Password rules | Refuse common passwords; keep the 10-character minimum |
| Q14 | Rollback | Deploy the last good version again; never downgrade the live database |
| Q15 | Azure monitoring | Azure Monitor + one alert on `/ready` |
| Q16 | Payment | A written non-goal |
| Q17 | HSTS | Azure only, short time first |
| Q18 | Page speed | Lazy routes; Lighthouse once in M5, LCP ≤ 2.5 s |

**Doc updates these need (each shown to the owner before saving):** ADR-0005, ARCH 3.1 and DB_DESIGN engine line (PG 18); ARCH 12.2 (Kafka healthcheck); PRD 15.1 (M2 order F5a → F6 → F3 → F4 → F5b; CI grows from Stage 0; new bricks 1.2, 1.5, 2.7, 2.8, 4.1 and their hours); ARCH 12.5 + ADR-0010 (Azure shape, registry, OIDC deploy).

## 12. Risks
| Risk | Effect | Handling |
|---|---|---|
| Hours grow past ≈ 120 h | Later v1.0 | PRD cut order; measure after each milestone |
| Schema brick finds DDL errors | 1.1 takes longer | It is the cheapest moment to find them: no feature depends on them yet |
| Gemini free limits very low | Live evals and demos stall | Fake/recorded modes; caps per model; live evals over 2 days |
| Laptop RAM | Containers killed | `docker stats` per milestone; stop Jaeger/Kafka when idle |
| Azure blocks `BYPASSRLS` or lacks pgvector features | Deploy redesign | P2.0 spike before any Terraform |
| Student credit (~$50) | Money spent idle | Demo-on-demand + destroy |

## 13. Sources (read 2026-12-23)
- Project: `PRD.md` v1.13, `ARCHITECTURE.md` v1.12, `DB_DESIGN.md` v1.12 (§4 tables, §11 migrations, §13 tests), `GAPS.md`, ADRs 0001–0012, the code, Stitch MCP `list_screens` (project `13412987854438982072`).
- Azure: [PG supported versions](https://learn.microsoft.com/azure/postgresql/flexible-server/concepts-supported-versions) · [PG release notes](https://learn.microsoft.com/azure/postgresql/flexible-server/release-notes) · [Students](https://azure.microsoft.com/free/students/) · [free services](https://azure.microsoft.com/pricing/free-services/) · [Container Apps billing](https://learn.microsoft.com/azure/container-apps/billing) · [storage mounts](https://learn.microsoft.com/azure/container-apps/storage-mounts) · [SWA plans](https://learn.microsoft.com/azure/static-web-apps/plans) · [SWA quotas](https://learn.microsoft.com/azure/static-web-apps/quotas) · [Event Hubs Kafka](https://learn.microsoft.com/azure/event-hubs/azure-event-hubs-apache-kafka-overview) · [Retail Prices API](https://prices.azure.com/api/retail/prices)
