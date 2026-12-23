# Money Coach: Pre-Build Spec & Architecture Gap Review

**Reviewed on:** 2026-12-16  
**Outcome (2026-12-16):** every item was checked and the confirmed ones are patched; see [section 6](#6-outcome-of-each-item-2026-12-16). The text below is the original review, unchanged, so its line numbers refer to the earlier versions.  
**Status at review time:** **CONDITIONAL GO** — Fix the **5 High** gaps (and align the **7 Medium** + **7 Flow/Contract** gaps) before implementing the corresponding milestones.  
**Scope (files reviewed end-to-end):**
- [`docs/PRD.md`](PRD.md) (v1.3, 707 lines)
- [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) (v1.1, 836 lines)
- [`docs/DB_DESIGN.md`](DB_DESIGN.md) (v1.2, 1,161 lines)
- [`docs/decisions/0001`–`0012`](decisions/) (12 ADRs)

> **Evidence rule:** Every gap below is derived strictly from the text, SQL DDL, API routes, and flows present in the `.md` files above. No source code exists yet in `D:\Info_Mind_AI`.

---

## 1. Executive Summary

The specifications are well above MVP standard—particularly the database isolation model (composite tenant FKs, `ENABLE + FORCE ROW LEVEL SECURITY`, `mc_definer` split, hot `data_versions` table) and the CloudEvents transactional outbox design.

However, cross-referencing the PRD, Architecture, DB Design, and ADRs uncovered **5 High gaps** that will cause security/isolation regressions, unimplementable flows, or broken features if coded as written, plus **7 Medium gaps** and **7 Flow/Contract drifts**.

| ID | Severity | Area | Fails at | Primary Files |
|---|---|---|---|---|
| **H1** | High | Optimistic locking (`If-Match` / `412`) vs cross-user `404` & missing `GET /{id}` / `ETag` API contracts | M2 (`F5`, `F6`) | `DB_DESIGN.md`, `ADR-0012`, `ARCHITECTURE.md`, `PRD.md` |
| **H2** | High | `LLMGateway` puts `fake`/`recorded` mode ahead of quotas, PII masking, and `llm_usage` | M3/M4 (`F7`, `F14`, `F16`) | `ARCHITECTURE.md`, `PRD.md` |
| **H3** | High | `propose_budget` → SSE `confirm` → `set_budget` token stripping & missing payload store | M4 (`F12`, `F13`) | `ARCHITECTURE.md`, `DB_DESIGN.md`, `PRD.md` |
| **H4** | High | `output_guard → stream` order contradicts live token streaming (`< 3 s` first token) | M4 (`F12`, `F14`) | `ARCHITECTURE.md`, `PRD.md` |
| **H5** | High | Replacing a knowledge doc (`PUT /admin/docs/{id}`) immediately hides `v1` from RAG search | M4/M5 (`F11`, `F16`) | `DB_DESIGN.md`, `PRD.md` |
| **M1** | Medium | `merchant-embed` has no recovery path at 70% quota; `ops.dead_letters` lacks `consumer_group` | M3/M4 (`F7`, `F11`, `F16`) | `PRD.md`, `ARCHITECTURE.md`, `DB_DESIGN.md` |
| **M2** | Medium | Dashboard FX range fetch (`month_start`–`month_end`) misses weekend/holiday rates on the 1st | M2 (`F9`) | `ARCHITECTURE.md`, `DB_DESIGN.md`, `PRD.md` |
| **M3** | Medium | Row fingerprint (`BR-I4`) omits `debit`/`credit` direction and breaks on 2+ manual duplicates | M2/M3 (`F5`, `F7`) | `PRD.md` |
| **M4** | Medium | `user_rules` and `merchant_category_cache` can assign wrong-group categories (`MM1` violation) | M3 (`F7`) | `PRD.md`, `DB_DESIGN.md` |
| **M5** | Medium | Mid-import account deletion (`DELETE /me`) races `import-worker` commit; DLQ job-status update omitted | M3 (`F7`, `F3`) | `ARCHITECTURE.md`, `DB_DESIGN.md`, `PRD.md` |
| **M6** | Medium | Coach client disconnect / `120 s` timeout desyncs `ai.chat_messages` and `ai.checkpoints` | M4 (`F12`) | `DB_DESIGN.md`, `PRD.md` |
| **M7** | Medium | `opentelemetry-instrumentation-aiokafka` overwrites `outbox.headers["traceparent"]` in relay | M3 (`F7`, `ADR-0006`) | `ARCHITECTURE.md`, `ADR-0006` |

---

## 2. High Gaps (Must Fix Before Affected Milestone)

### H1. Optimistic locking (`If-Match` / `412`) breaks cross-user `404` isolation and lacks API contracts
* **Where:**
  * `DB_DESIGN.md` §7 (lines 847–855) & §8 (lines 925–928)
  * `ADR-0012` D8 (line 49)
  * `ARCHITECTURE.md` §5 (line 211) & §8 (lines 326–346)
  * `PRD.md` F2 acceptance (line 218) & §11 (line 525)
* **Evidence:**
  * `DB_DESIGN.md` line 853–854 specifies:
    ```sql
    WHERE id = CAST(:id AS uuid) AND user_id = (SELECT app.current_user_id()) AND row_version = :if_match
    RETURNING row_version; -- 0 rows → 412 Precondition Failed
    ```
  * `PRD.md` §11 requires: *"404 (not 403) for other users' resources so IDs can't be probed"*, and F2 acceptance requires: *"user A cannot read user B's transaction by ID (404)"*.
  * `ADR-0012` D8 states: *"`GET` returns an `ETag`; `PATCH`/`DELETE` require `If-Match`; a mismatch returns **412** (RFC 9110)"*, and `DB_DESIGN.md` line 925 applies this to `users, templates, categories, transactions, chat_threads, knowledge_docs`.
  * Yet `ARCHITECTURE.md` §8 has **no** single-resource `GET` endpoint for 4 of those 6 tables (`categories`, `transactions`, `chat_threads`, `admin/docs` only expose list/aggregate `GET`s, which cannot return per-row HTTP `ETag` headers), **no** API convention for `ETag`/`If-Match`/`412`/`428` in §8, and `DB_DESIGN.md` line 928's `chat_threads` soft-delete SQL omits `AND row_version = :if_match`.
* **Why & when it fails:**
  * **Security leak (ID probing):** In M2 (`F5`/`F6`), if User A sends `PATCH /transactions/{user_B_txn_id}` with `If-Match: "1"`, RLS filters User B's row out and returns `0 rows`. Turning `0 rows` directly into `412` tells User A the endpoint treated it as a version mismatch rather than missing, and returns `412` on deleted rows as well.
  * **Frontend/API contract mismatch:** In M2 (`F6` hand-written React screen), the frontend has no `GET /transactions/{id}` to fetch an HTTP `ETag` header before `PATCH` or `DELETE` (including `BR-C10`'s undo-toast delete).
* **Recommended fix:**
  1. When a conditional `UPDATE` / `DELETE` returns `0 rows`, run `SELECT 1 FROM <table> WHERE id = :id` (under RLS) to return `404` when absent/other-user and `412` only when the row exists for this user with a different `row_version`.
  2. Document in `ARCHITECTURE.md` §8: the exact `ETag` format (e.g., `"1"`), missing-header status (`428 Precondition Required` or `400`), whether `row_version` in list item JSON serves as the version token (or add `GET /{resource}/{id}`), and whether `DELETE /coach/threads/{id}` and `POST /transactions/bulk` use `If-Match`.

---

### H2. `LLMGateway` runs `Mode` (`fake` / `recorded`) before quotas, PII masking, and `llm_usage`
* **Where:**
  * `ARCHITECTURE.md` §10.1 (lines 386–400)
  * `PRD.md` §6 (line 87), F14 acceptance (line 424), F16 Usage (line 448), MM7 (line 186)
* **Evidence:**
  * `ARCHITECTURE.md` §10.1 lists the gateway execution order as:
    > 1. **Mode:** `fake` returns a canned reply; `recorded` looks up a reply by a hash of model + messages + params (a miss is an error); `live` calls Gemini.  
    > 2. **Global cap and priority** (MM7)...  
    > 3. **Per-user quota.**  
    > 4. **PII masking** (BR-SG2).  
    > 5. **The call**, with a timeout and 3 retries with backoff.  
    > 6. **Usage record:** the gateway is the single writer of `llm_usage`, for every purpose.  
    > 7. **LangSmith trace**, with inputs and outputs masked.
* **Why & when it fails:**
  * Returning at Step 1 for `fake` or `recorded` skips Steps 2, 3, 4, and 6.
  * Because `LLM_MODE=fake` is the primary mode for local dev and CI (`PRD.md` line 87), you cannot verify `F14` PII masking (*"masked text appears in the logs instead of raw numbers"*), `BR-G5` / `MM7` daily quota and tier degradation tests, or `F16` Admin Usage (`llm_usage` rows) without calling live Gemini.
* **Recommended fix:** Move the `fake` / `recorded` / `live` branch to **Step 5** only, so Steps 2–4 (quotas/caps/PII masking—with configurable caps in CI) and Step 6 (`llm_usage` write) execute identically across all modes, and only Step 7 (LangSmith upload) is gated to `live` (or `EVAL_LANGSMITH=true`). Note also that `recorded` lookup hashes must use the **post-masked** prompt from Step 4.

---

### H3. `propose_budget` → SSE `confirm` → `set_budget` handshake is underspecified and leaks/loses state
* **Where:**
  * `ARCHITECTURE.md` §7 (line 312), §8 (lines 345, 352), §10.2 (lines 418–423)
  * `PRD.md` BR-M3 (line 410), BR-G2 (line 397), S11 (line 505)
  * `DB_DESIGN.md` §4.3 (`ai.chat_messages`, lines 420–431)
* **Evidence:**
  * `ARCHITECTURE.md` §10.2 states:
    1. `propose_budget` (an MCP tool in the `mcp` container) creates the proposal and a single-use token bound to user + thread + SHA-256 of the payload.
    2. *"The token is removed from the tool result before the model sees it. It goes to the browser only as an SSE `confirm` event."*
  * `ARCHITECTURE.md` §7 line 312 stores in Redis: `confirm:{sha256(token)} → {user, thread, payload_hash}`.
  * `ARCHITECTURE.md` §8 line 345 defines `POST /coach/threads/{id}/confirm` with no request schema.
  * `DB_DESIGN.md` `ai.chat_messages` columns are `(id, user_id, thread_id, role, content, sources, created_at)`—with no proposal/confirm field.
* **Why & when it fails:**
  1. **Token interception gap:** Standard `langchain[mcp]` tool wrappers pass the MCP tool result directly into `ToolMessage.content`, which is immediately fed to the LLM and saved into `AsyncPostgresSaver` (`ai.checkpoints`). Unless a custom wrapper intercepts MCP `CallToolResult` (or `structuredContent` / `_meta`) *before* `ToolMessage` creation and checkpointing—or `propose_budget` writes a short-lived pending proposal to Redis keyed by `proposal_id` that `api` resolves after the tool call—the token either leaks to the LLM/checkpoints or never reaches the SSE `confirm` event.
  2. **Missing budget payload on confirm:** Redis `confirm:{sha256(token)}` stores only `payload_hash`, not the budgets array itself. Either Redis must store the proposed budgets alongside `payload_hash`, or `POST /coach/threads/{id}/confirm` must be explicitly specified to accept `{confirmation_token, budgets}` so `set_budget` can hash `budgets`, verify against `payload_hash`, and apply them.
  3. **Reload loss:** Reloading `S11` calls `GET /coach/threads/{id}/messages`, which reads `ai.chat_messages`. Because `ai.chat_messages` stores only `content` and `sources`, any unconfirmed "Apply these budgets?" card disappears on refresh.
* **Recommended fix:** Define the exact MCP return envelope vs `ToolMessage` sanitization in `api`, store `{user, thread, budgets, payload_hash}` (or require `{confirmation_token, budgets}` in `POST /coach/threads/{id}/confirm`), and decide whether pending proposals survive page reload (e.g., via `ai.chat_messages.metadata` or UI-only ephemeral card).

---

### H4. `output_guard → stream` order contradicts live streaming (`< 3 s` first token)
* **Where:**
  * `ARCHITECTURE.md` §10.2 graph diagram (lines 406–412) & §8 SSE kinds (lines 349–355)
  * `PRD.md` BR-G3 (line 398), BR-SG4 (line 422), §12 (line 542)
* **Evidence:**
  * `ARCHITECTURE.md` line 410 draws: `router → agent → output_guard (schema, securities block) → stream → END`.
  * `PRD.md` BR-G3 states answers stream word by word, and §12 targets `coach first token < 3 s`.
  * `ARCHITECTURE.md` §8 defines SSE events: `token`, `sources`, `confirm`, `error`, `done`.
* **Why & when it fails:**
  * Running `output_guard` *before* `stream` requires buffering the entire LLM response in memory before emitting the first SSE `token` event—meaning **no live LLM streaming** and failing `< 3 s` first-token latency on longer responses.
  * Conversely, streaming LLM tokens live *before* `output_guard` sends disallowed investment advice to the browser before `output_guard` can block it, and §8 defines no `replace` / `redact` SSE event to retract rendered text.
* **Recommended fix:** Pick and document one explicit strategy before M4:
  * **Option A (True streaming + post-check):** Stream tokens live; run `output_guard` incrementally on sentence/window boundaries or at turn end; add an SSE `replace` (or `error`) event that tells the frontend to replace the streamed bubble with the SEBI refusal.
  * **Option B (Buffered guard + simulated chunking):** Keep `output_guard → stream` and explicitly note that tokens are chunk-streamed *after* full-response validation (accepting the TTFT trade-off on multi-tool turns).

---

### H5. Replacing a knowledge doc (`PUT /admin/docs/{id}`) breaks live RAG search during/after indexing
* **Where:**
  * `DB_DESIGN.md` §4.3 (`ai.knowledge_docs`, lines 433–446) & §7 (lines 877–886)
  * `PRD.md` BR-R6 (line 381), F16 (line 447)
* **Evidence:**
  * `DB_DESIGN.md` line 437–440 defines one `version` and one `status` (`'indexing' | 'ready' | 'failed'`) on `ai.knowledge_docs`.
  * `DB_DESIGN.md` lines 877 & 885 filter hybrid search by: `JOIN ai.knowledge_docs d ON d.id = c.doc_id AND d.status = 'ready'`.
* **Why & when it fails:**
  * When an admin replaces an existing `ready` document via `PUT /admin/docs/{id}`, resetting `status = 'indexing'` immediately excludes that document's existing `v1` chunks from every user's RAG search while `doc-ingest` runs.
  * If `doc-ingest` fails (e.g., global embed cap hits 70%), `status` stays `'failed'` and `v1` remains invisible (or deleted if chunks were cleared first).
* **Recommended fix:** Add `active_version integer` (nullable until first `ready`) or keep `status = 'ready'` while tracking `indexing_version`/`indexing_status` separately, and have `doc-ingest` replace `ai.doc_chunks` + flip `active_version` in **one DB transaction** only after all new embeddings succeed.

---

## 3. Medium Gaps (Concurrency, Edge Cases & Missing Operational Paths)

### M1. `merchant-embed` has no recovery path at 70% quota, and DLQs lack `consumer_group`
* **Where:** `PRD.md` MM7 (line 186), `ARCHITECTURE.md` §6 (lines 270–299) & §10.1 (line 390), `DB_DESIGN.md` §4.4 (`ops.dead_letters`, lines 547–557).
* **Evidence & Why it fails:**
  * Background embeddings pause at 70% of the global `embed` cap. When `LLMGateway` rejects `merchant-embed` at ≥ 70%:
    * Raising an exception triggers 3 retries → sends valid `transactions.changed` messages to `transactions.changed.dlq` and writes false failures to `ops.dead_letters`.
    * Swallowing the cap and committing the Kafka offset + `ops.processed_messages` permanently skips embedding those merchants—and `ARCHITECTURE.md` §6 schedulers have **no** `merchant_embeddings` backfill job.
  * Additionally, `budget-alerts` and `merchant-embed` are two separate consumer groups on `transactions.changed` (`ARCHITECTURE.md` line 270) sharing `transactions.changed.dlq`, yet `ops.dead_letters` has no `consumer_group` column, so Admin "Failed jobs" (`S19`) cannot identify which consumer failed.
* **Recommended fix:** Add `consumer_group text` to `ops.dead_letters`; on 70% cap in `merchant-embed`, either skip without failing and run a daily/hourly `mc_jobs` scheduler to embed missing `(user_id, merchant_key)` pairs once quota resets, or pause the `merchant-embed` consumer loop until Pacific midnight.

### M2. Dashboard FX range call (`month_start`–`month_end`) misses weekend/holiday rates on the 1st
* **Where:** `ARCHITECTURE.md` §11 Dashboard (lines 494–501), `PRD.md` BR-C2 (line 269), `DB_DESIGN.md` §7 (lines 818–833).
* **Evidence & Why it fails:**
  * `BR-C2` and `ARCHITECTURE.md` §11 line 500 convert display amounts per `txn_date` using the latest `rate_date ≤ txn_date` in `money.fx_rates`.
  * Line 496 populates `fx_rates` for a month via *"one Frankfurter range call (`from` / `to`)"*. When the 1st of a month falls on a weekend or ECB holiday (e.g., `2026-11-01` Sunday, `2027-01-01`), Frankfurter returns no rate on the 1st. Fetching only `[month_start, month_end]` omits the prior business day (e.g., `2026-10-30`), causing the `rate_date ≤ txn_date` join to return `NULL` for transactions on the 1st. Also, `DB_DESIGN.md` §7 omits the display-currency SQL query entirely.
* **Recommended fix:** Fetch `from = month_start - 10 days` (to safely span weekends + holiday clusters) and add the exact display-currency `LEFT JOIN LATERAL` SQL query (including the `display == base` short-circuit) to `DB_DESIGN.md` §7.

### M3. Row fingerprint (`BR-I4`) omits transaction direction (`debit`/`credit`) and breaks on 2+ manual duplicates
* **Where:** `PRD.md` BR-I4 (lines 308–312), BR-C8 (line 275).
* **Evidence & Why it fails:**
  * `BR-I4` defines `fingerprint = hash(user, date, amount, currency, normalised description, occurrence number)`—omitting direction (`debit`/`credit`). A ₹500 `AMAZON` purchase (manual or earlier CSV) and a ₹500 `AMAZON` refund on the same day both hash with `occurrence = 1`, causing the refund to be falsely skipped as `"matched an existing entry"`.
  * `BR-I4` also states *"manual entries use 1"*. If a user manually saves two identical ₹40 teas on one day (confirming `BR-C8`'s duplicate warning), both store `occurrence = 1`. When the bank CSV arrives with those 2 teas, CSV Row 1 (`occurrence = 1`) is skipped and CSV Row 2 (`occurrence = 2`) is imported as a 3rd tea.
* **Recommended fix:** Include transaction direction (`inflow` vs `outflow`, i.e., `credit`/`income`/`refund` vs `debit`/`expense`/`savings`, or `type`) in the fingerprint input, and for manual duplicates either increment `occurrence` per matching existing rows or document the exact collision behavior.

### M4. `user_rules` and `merchant_category_cache` can violate `MM1` on mixed-type merchants
* **Where:** `PRD.md` MM1 (line 162), BR-I6 (lines 314–320), `DB_DESIGN.md` §4.2 (lines 328–350).
* **Evidence & Why it fails:**
  * `MM1` requires: *"The entry form and the categoriser only offer categories from the group that matches the type."*
  * `money.user_rules` and `money.merchant_category_cache` have `UNIQUE (user_id, merchant_key)` with no `type`/`grp` key. If `PAYTM` is cached/ruled to `Shopping` (`grp = 'expenses'`), and a future CSV row is an `income` transaction with `merchant_key = 'PAYTM'`, `BR-I6` Step 1 checks only for archived categories (`BR-T9`) and would assign an `Expenses` category to an `income` row (with no DB constraint blocking it).
* **Recommended fix:** Either key `user_rules` and `merchant_category_cache` by `(user_id, merchant_key, grp)` (or `type`), or explicitly require `BR-I6` Steps 1 and 3 to verify `category.grp` matches the row's allowed group and fall through if mismatched.

### M5. Mid-import account deletion (`DELETE /me`) races `import-worker` commit; DLQ job-status update omitted
* **Where:** `ARCHITECTURE.md` §6 (lines 285–289) & §11 (lines 480–486), `DB_DESIGN.md` lines 258, 284, 577–584, 801, `PRD.md` BR-I9 (line 323).
* **Evidence & Why it fails:**
  * `import-worker` checks the deleted-users tombstone in Step 5 *before* calling Gemini (outside any DB transaction per `DB_DESIGN.md` §6.3). If the user deletes their account during the Gemini calls, `auth.users` and `money.import_jobs` cascade-delete. When Step 6 starts the commit transaction and inserts into `money.transactions`, it hits a `23503` FK violation (`user_id → auth.users`), triggering 3 retries + a dead-letter row.
  * Additionally, `ARCHITECTURE.md` §6's DLQ handler updates `ops.dead_letters` (`DB_DESIGN.md` lines 578–584) but omits updating `money.import_jobs.status = 'failed'` (required by `BR-I9` to stop the 3 s UI poll and satisfy `import_jobs_file_key WHERE status <> 'failed'` so the user can re-upload). Also check `aiokafka` `max_poll_interval_ms` for 5,000-row live-LLM imports (up to 100 batches of 50).
* **Recommended fix:** Re-check `auth.deleted_users` at the start of Step 6's commit transaction (dropping cleanly if present), explicitly document setting `import_jobs.status = 'failed'` / `export_jobs.status = 'failed'` in the DLQ path (and handling malformed messages whose payload lacks `job_id`), and tune `max_poll_interval_ms` + atomic `UPDATE import_jobs SET status = 'processing' WHERE id = :id AND status = 'queued'` claiming.

### M6. Coach disconnect / `120 s` timeout desyncs `ai.chat_messages` and `ai.checkpoints`
* **Where:** `DB_DESIGN.md` §4.3 (lines 420–431) & §8 (lines 926–928), `PRD.md` BR-G3 (line 398).
* **Evidence & Why it fails:**
  * `ai.chat_messages` backs the thread UI (`GET /coach/threads/{id}/messages`), while `AsyncPostgresSaver` (`ai.checkpoints`) backs LangGraph memory. Neither doc specifies whether `user` / `assistant` rows are written to `ai.chat_messages` before or after the LangGraph run, or what happens on client disconnect (`BR-G3`) or `asyncio.timeout(120)`.
  * If LangGraph writes intermediate tool checkpoints before cancellation while `ai.chat_messages` is only written at turn completion, history and agent memory diverge; and if `DELETE /me` ran mid-turn, a post-stream `INSERT INTO ai.chat_messages` fails with `23503`.
* **Recommended fix:** Document exact persistence timing (e.g., persist user message before invoking LangGraph, persist partial/error assistant notice in `finally` on disconnect/timeout, and catch `23503`/check thread non-deleted before final insert).

### M7. `opentelemetry-instrumentation-aiokafka` conflicts with `outbox` `traceparent` propagation
* **Where:** `ARCHITECTURE.md` §3.2 (line 132) & §6 (lines 277, 282), `ADR-0006` (lines 63, 75).
* **Evidence & Why it fails:**
  * `ADR-0006` requires the outbox relay (`worker/relay.py`) to inject `outbox.headers["traceparent"]` into Kafka headers so the consumer span shares the originating API request's `trace_id`.
  * Because `relay.py` runs in `worker` outside the API request span, `opentelemetry-instrumentation-aiokafka`'s producer instrumentation automatically injects the *relay's* active span context on `send()`, overwriting `outbox.headers["traceparent"]` unless the relay explicitly extracts `outbox.headers["traceparent"]` and attaches that parent context around each `send()`.
* **Recommended fix:** Specify in `ARCHITECTURE.md` §6 / `ADR-0006` that `worker/relay.py` extracts `traceparent` per outbox row and runs `producer.send()` inside that extracted OTel context (or creates a child producer span under the extracted parent).

---

## 4. Flow & Cross-Document Contract Drifts (Cleanup Before F1)

1. **Sign-up vs Onboarding template creation:** `DB_DESIGN.md` lines 656–659 says the sign-up transaction *"inserts `money.data_versions`, the template copy and its categories"*, contradicting `PRD.md` J1 (line 480) and `ARCHITECTURE.md` §8 (line 336), where template selection happens later in `POST /me/onboarding`.
2. **Dead endpoint `POST /templates/copy`:** Listed in `ARCHITECTURE.md` §8 (line 337), yet `POST /me/onboarding` already creates the user's single template (`409` if already onboarded) and `templates_one_per_user_key` (`DB_DESIGN.md` line 210) forbids a second template per user. Either remove `POST /templates/copy` or specify pre-transaction template replacement.
3. **Category merge (`BR-T8`) edge cases:** Both `Uncategorised` and `Transfer` share `grp = 'system'` (`DB_DESIGN.md` line 217), so `BR-T8` ("same group") must explicitly forbid merging `system` categories. Also specify how versioned `money.budgets` rows (`effective_from`, `amount IS NULL` tombstones) transfer when *"the target takes it over"*, and prevent `PUT /budgets?month` (`ARCHITECTURE.md` line 344) from mutating past months (`BR-B1`).
4. **Custom fields JSONB schema (`BR-T4`, `S12`):** `DB_DESIGN.md` line 201 checks only `jsonb_typeof(fields) = 'array'` and line 299 checks `jsonb_typeof(custom_fields) = 'object'`. Lock an immutable field `id`/`key` separate from display `label` so renaming a custom field (`S12`) does not orphan historical values in `transactions.custom_fields`.
5. **Migration `0001` `downgrade()` vs `ops` schema:** Because `ops` is created in `db/bootstrap.sql` (`DB_DESIGN.md` line 77) and holds `ops.alembic_version`, `0001`'s `downgrade()` cannot `DROP SCHEMA ops CASCADE` and must explicitly `DROP TABLE` on `ops.outbox`, `ops.processed_messages`, `ops.dead_letters`, and `ops.audit_log`, or the CI `upgrade → downgrade → upgrade` test (`DB_DESIGN.md` line 1032) will fail on re-upgrade.
6. **Local storage HMAC secret missing from `ADR-0008`:** `ADR-0008` line 38 mentions *"two key files plus one secret in `.env`"*, likely for local `GET /files/{key}?exp&sig` (`ARCHITECTURE.md` line 342), but omits it from the token table (lines 55–61); `GET /files/{key:path}` must also enforce path-traversal validation. Also note `mc_mcp` lacks `SELECT` on `ops.outbox`, so `set_budget` must not use `INSERT INTO ops.outbox ... RETURNING`.
7. **Stale summary numbers in `PRD.md`:** `PRD.md` line 7 still references `ADRs 0001–0010` (missing `0011–0012`), and lines 128, 603, and 700 still state `73.5 h` instead of `≈ 88.5 h` (lines 126, 588–590).

---

## 5. Pre-Build Action Checklist (By Milestone)

- [ ] **Before M1 (`F1`–`F2`):** Update `DB_DESIGN.md` sign-up note (move template copy to onboarding); ensure `0001` `downgrade()` drops the 4 `ops.*` tables explicitly; document local-storage HMAC secret in `ADR-0008`; sync stale header/hours in `PRD.md`.
- [ ] **Before M2 (`F3`–`F6`, `F9`):** Resolve **H1** (404 vs 412 check + `ETag`/`If-Match` API contract + list item versions); remove or clarify `POST /templates/copy`; define `templates.fields` immutable `key` schema; fix **M2** (`month_start - 10 days` FX range + add display-currency SQL to `DB_DESIGN.md` §7); guard `PUT /budgets` against past months; update **M3** fingerprint spec with direction.
- [ ] **Before M3 (`F7`, `F8`, `F10`):** Fix **H2** (`LLMGateway` mode placement at Step 5); fix **M4** (group check in `user_rules` / `merchant_category_cache`); fix **M5** (tombstone re-check in commit tx + `import_jobs.status = 'failed'` in DLQ + `max_poll_interval_ms`); add `consumer_group` to `ops.dead_letters` (**M1**); specify OTel context extraction in `worker/relay.py` (**M7**).
- [ ] **Before M4 (`F11`–`F15`):** Resolve **H3** (`propose_budget` token isolation + payload persistence on confirm); resolve **H4** (`output_guard` vs live streaming contract); resolve **H5** (`knowledge_docs` `active_version` / zero-downtime replacement); decide **M1** (`merchant-embed` 70% cap recovery); define **M6** (`ai.chat_messages` persistence on cancel/timeout).

---

## 6. Outcome of each item (2026-12-16)

Each item was checked against the documents, the pinned library source and live services before anything was changed. Patched in `PRD.md` v1.4, `ARCHITECTURE.md` v1.2, `DB_DESIGN.md` v1.3, ADR-0008 and ADR-0012.

| Item | Real gap? | What was done |
|---|---|---|
| H1 | Yes (medium) | 404 vs 412 check, 428, `row_version` in list rows, bulk versions. The ID-probing claim does not hold: an ID that doesn't exist also returned 412, so the answers could not be told apart |
| H2 | Yes (medium) | Mode now affects only the call step; separate counters per mode |
| H3 | Yes (high) | `api` creates the token, so it is never in a tool result; confirm body defined. The card not surviving a page reload is intended |
| H4 | Yes (high) | Owner's choice: check sentence by sentence; `replace` event added |
| H5 | Yes (medium) | New chunks replace old ones in one transaction; search no longer filters on status. No `active_version` column is needed |
| M1 | Yes (medium) | Hourly catch-up job; "paused" is not an error; `consumer_group` added |
| M2 | **No** | Live test of `api.frankfurter.dev/v1` for months starting 2026-11-01, 2026-08-01, 2026-01-01 and 2025-06-01: each reply starts with the previous working day (for example 2026-10-30), so the 1st always has a rate |
| M3 | Yes (medium) | Direction added to the fingerprint; confirmed duplicates take the next free number |
| M4 | Yes (low to medium) | A rule, keyword or cached answer that doesn't fit the row is skipped |
| M5 | **Mostly no** | The retry already sees the tombstone and drops the job, and ARCHITECTURE §12 already set the job to `failed`. Added: limits for long imports. **Rejected:** claiming jobs with `status = 'queued'`, because after a crash the redelivered job is `processing` and would stay stuck forever |
| M6 | Yes (medium) | When each message is saved is defined; unfinished tool calls are removed from agent memory |
| M7 | **No** | In the pinned version (0.67b1) the library appends its header and the reader returns the first match, so the saved `traceparent` wins |
| Section 4, items 1, 4, 6, 7 | Yes (low; item 6 medium) | Fixed. Item 6: the coach's database role would have been refused when saving a budget |
| Section 4, items 2, 3, 5 | Wording only | Clarified. `POST /templates/copy` is marked as not built, not removed |

**Found while checking, also fixed:**
- Agent memory was deleted right after an account deletion, which contradicted the 5-minute wait (DB_DESIGN choice E).
- The independent check of the patches found 7 more, two of them caused by the patches: savings rules skipped on plain debits, and a failed re-categorisation marking a finished import as failed. The other five: fields missing from the transaction list, ORM inserts by the coach's role, files left behind after an account deletion, old exchange rates used silently, and empty merchant names treated as a real merchant.
- A final check of those seven fixes found one more: re-running categorisation didn't say how to treat rows already saved. Fixed in BR-I6.

**Still open:** none of the SQL has been run on a real database (DB_DESIGN §13).
