# Money Coach: Product Requirements Document (PRD)

**Phase 1 MVP · v1.14 · 2026-12-24** (v1.1 adds fixes from an independent gap review, see section 16.3; v1.2 adds the transactional outbox, see section 16.4; v1.3 aligns the PRD with the accepted architecture after two traceability audits: ≈ 83 h, OpenTelemetry trace IDs, one writer for LLM usage, LangSmith experiments, confirm-only `set_budget`, Phase 2 tool list; the database design then moved RLS into Phase 1 and the total to ≈ 88.5 h, see ADR-0011, ADR-0012 and DB_DESIGN.md; v1.4 clarifies rules after the pre-build gap review in GAPS.md: BR-T4, BR-T8, BR-C2, BR-C8, BR-I4, BR-I6, BR-G3, BR-SG4, BR-R6, MM4, MM7; v1.5 adds three AI techniques at the owner's request: reranking BR-R7, self-correcting search BR-R8, long chats BR-G8; v1.6 adds model routing BR-G10, semantic caching BR-R9 and memory across chats BR-G11; v1.7 applies the final pre-build review: BR-C8, BR-D3, BR-I4, BR-I5, BR-I7, BR-I10, BR-L3, BR-SG4, BR-T8, BR-G3, F17; v1.8 adds the Phase 2 scaling plan to section 13, with no change to Phase 1; v1.9 adds a circuit breaker with jitter, user feedback BR-G12, Phase 2 backups and a migration rule; v1.10 adds list rules LR1–LR4 in section 7.4 (paging, page size, sort order, category order), each decided by the owner after the screen audit of 2026-12-21; the same day it also settles the usage day (UTC, LR2a), 20 chat messages per load and the S16/S17 order; v1.11 adds the screen rules in section 7.5 and the fixes from the independent UX review of the same day: BR-T3, BR-T10, BR-T11, BR-C10, BR-L2, BR-L5, BR-B6, BR-G4, BR-M3, BR-V2, F16 and the screen table, each decided by the owner; v1.12 adds two owner decisions from the build-readiness check of 2026-12-23: how the app learns that an account is disabled (BR-A7) and where an admin lands and changes their password (BR-A10, J9); v1.13 settles the nine remaining doc decisions from the same check, each decided by the owner: BR-T12 (was a second BR-T10), BR-T13, F3 step 2, BR-T1, BR-L2, BR-D5, BR-G4, BR-V2, F17, MM6, section 4.2 and the S4, S5, S6 and S8 rows; v1.14 adds eight owner decisions from the coverage check of 2026-12-24: more sign-in limits (BR-A5, F20), a common-password check (BR-A1), payments as a non-goal (3.2), a page-load target (section 12), and CAPTCHA, rollback, cloud monitoring and HSTS in Phase 2 (section 13))

| | |
|---|---|
| Status | **FINAL: finalised by the owner, 2026-12-15.** Architecture: `docs/ARCHITECTURE.md` v1.14, `docs/DB_DESIGN.md` v1.12 and ADRs 0001–0012 (all accepted). Build (F1) not started |
| Folder | `D:\Info_Mind_AI` |
| Decided in | Planning call and chat on 2026-12-15 (feature list, hours, hybrid build). Some items carried over from `D:\money-coach\docs\PLAN.md` v2 (2026-12-14) are marked *(from v2)* |
| Structure | Anthropic `write-spec` layout (problem, goals, P0/P1/P2 requirements, metrics), plus screen-by-screen specs, roles, a missing-screens check, security, AI, system design and learning notes |

---

## 1. One-line pitch
Money Coach is a personal-finance web app. You track money with a template that fits your life, import bank-statement CSVs, and set budgets. An AI coach then explains where your money went and helps you plan. **Code does the maths. The AI explains, and it never gives investment advice.**

## 2. Problem statement
- **User problem:** People don't know where their money goes. Spreadsheets are manual. Budgeting apps show charts but don't explain or coach. General chatbots get numbers wrong, or slip into stock tips that are regulated in India.
- **Owner's problem (the real reason for Phase 1):** to become **interview-ready for AI Engineer / Full-stack AI roles**. That needs one project the owner can explain end to end and change live. It must cover full-stack basics, system design (async, Kafka, Redis, rate limiting, caching) and modern AI (RAG, hybrid search, agents, multi-agent, MCP, guardrails, evals).
- **Cost of not solving it:** a tutorial-style portfolio with no depth, which falls apart in follow-up questions.

## 3. Goals and non-goals

### 3.1 Goals
| # | Goal | How we know |
|---|---|---|
| G1 | A working, demo-able money app with real flows: sign up → template → add or import → dashboard → budget → coach | A new user reaches their first insight in under 3 minutes with sample data |
| G2 | Every system-design concept the owner wants is used in a real feature, not as decoration | Each concept maps to a feature (section 7.2) |
| G3 | Every AI concept is used in the coach and measured | The eval suite runs with one command and in CI |
| G4 | The owner learns while building | 15–20 minute explanation after each feature, plus an explain note; 6 core parts + 1 CRUD + 1 screen hand-written |
| G5 | Safe by design | Investment-advice traps are refused 100% of the time; zero cross-user data leaks in tests |

### 3.2 Non-goals (Phase 1)
| Non-goal | Why |
|---|---|
| Real users or real bank data | Data-protection law (DPDP), SEBI rules, and the Gemini free tier may use prompts. **Synthetic data only** |
| Investment, fund or stock recommendations | SEBI investment-adviser rules. The app is a "money coach", never an "adviser" |
| Live bank connections (Account Aggregator) | Requires a regulated FIU licence |
| Payments, paid plans or money transfers | The app records spending; it never charges anyone or moves money, and it has nothing to sell (owner's choice, 2026-12-24) |
| Load balancing, load tests, cloud deploy | Moved to Phase 2 (decided 2026-12-15) |
| Drag-and-drop template builder, PDF/receipt parsing, email sending | Too big for Phase 1; listed in Phase 2 |
| Mobile app | Web only. The UI must still work on a phone-width screen |

## 4. Users and roles

### 4.1 Personas (synthetic demo data)
| Persona | Template | Story |
|---|---|---|
| Arjun, 26, salaried, Chennai | Salaried professional | Salary comes in, but money is gone by the 20th. Food delivery and subscriptions creep up |
| Meena, 21, student | Student | Stipend and pocket money; wants to stay under a monthly limit |
| Karthik, 30, freelancer | Freelancer | Irregular income in INR and USD; needs to know true monthly spend |

### 4.2 Roles and permissions
There are two roles. Every user signs up as **User**. **Admin** is created only by a seed or CLI command, never through sign-up.

| Action | User | Admin |
|---|---|---|
| Manage own template, transactions, budgets, imports, exports, coach chats | ✓ (own data only) | ✗ (has no money data of their own) |
| Read any other person's transactions, chats or files | ✗ | **✗, never.** No API endpoint exists for it |
| Manage default templates | ✗ | ✓ |
| Manage the knowledge library (coach documents) | ✗ | ✓ |
| View users list (email, status, dates, counts only) | ✗ | ✓ |
| Disable / enable a user account | ✗ | ✓ (cannot disable themself) |
| Change own password | ✓ (Settings, S14) | ✓ (admin account menu, BR-A10) |
| View usage (LLM calls, tokens, cost), eval scores, failed jobs (imports, exports, guide indexing) | ✗ | ✓ (totals only, no content) |

## 5. Hard rules (non-negotiable)
| Rule | Why |
|---|---|
| Never recommend specific funds, stocks or buy/sell actions; point to "a SEBI-registered investment adviser" | SEBI rules; an "educational" label doesn't exempt specific advice *(from v2)* |
| Synthetic data only | DPDP, and the Gemini free-tier data terms *(from v2)* |
| Code calculates, the LLM explains | LLM arithmetic is unreliable; code is exactly testable |
| Money stored as `NUMERIC(14,2)`, never float; currency stored as an ISO 4217 code | Floats cause rounding errors |
| A transaction's date is a plain calendar `DATE` (as on the statement); system timestamps are `timestamptz`; "today" and daily limits use the user's time zone (default Asia/Kolkata) | Correct monthly totals; changing time zone never moves a transaction to another month |
| Every query is filtered by the logged-in user's ID, including inside AI tools | Stops data leaks between users |
| `.env` is git-ignored before the first commit | Secrets never reach GitHub |
| ₹0 spend | Local Docker + free tiers only |

## 6. Tech stack (locked)
| Layer | Choice |
|---|---|
| Frontend | React + TypeScript + Tailwind CSS + Vite, Redux Toolkit + RTK Query, React Router |
| Backend | Python, FastAPI, fully **async** (async endpoints, psycopg 3 async driver per ADR-0003, async Redis and Kafka clients) |
| Database access | SQLAlchemy 2 (async) + Alembic migrations for normal CRUD; **raw SQL** for heavy queries (hybrid search, dashboard totals) so they can be tuned with `EXPLAIN` |
| Database | PostgreSQL + pgvector |
| Cache, rate limits, token blacklist | Redis |
| Events | Kafka (single node, local) |
| File storage | Cloudflare R2 (S3-compatible), behind a `Storage` interface with a local-folder fallback (see risk R3) |
| LLM + embeddings | Gemini free tier via LangChain; `gemini-embedding-001` at 768 dimensions *(from v2)*; `LLM_MODE=fake` for development and CI |
| Agents | LangGraph *(from v2)* |
| Tool protocol | MCP server exposing Money Coach tools |
| Exchange rates | Frankfurter API (`api.frankfurter.dev/v1`, ECB reference rates): free, no API key, supports INR, historical rates by date. Checked live on 2026-12-15: USD→INR, SGD and JPY returned; **AED is not supported** |
| Run locally | Docker Compose (Postgres, Redis, Kafka, API, worker, MCP server, Jaeger); Vite dev server outside Docker |

---

## 7. Features and requirements

**Priority key:** **P0** = must ship in Phase 1. **P1** = ship if on time; first to cut. **P2** = Phase 2 (section 13).
**Hours** include the feature's API, React screens, tests and its 15–20 minute explanation.
**Writer:** **You** = owner writes the core logic, with Claude guiding (hints, not answers). **Claude** = Claude writes following your pattern, and you review.

### 7.1 Feature list
| # | Feature | Pri | Hours | Writer |
|---|---|---|---|---|
| F1 | Project setup and skeleton | P0 | 3 | Claude |
| F2 | Sign up, login, roles and account security | P0 | 4 | **You** (JWT + refresh core) |
| F3 | Onboarding and settings (currencies, delete account) | P0 | 2 | Claude |
| F4 | Personal-finance templates | P0 | 4 | Claude |
| F5 | Manual entry with currency conversion | P0 | 3 | **You** (the hand-written CRUD) |
| F6 | Transactions list: cursor pagination, filters, re-categorise | P0 | 1.5 | **You** (the hand-written React screen) |
| F7 | CSV import pipeline (R2 → outbox → Kafka → worker), transactional outbox, duplicates, dead-letter queue | P0 | 11 | **You** (outbox relay, Kafka consumer, DLQ) |
| F8 | Bulk export (background, expiring link) | P0 | 2 | Claude |
| F9 | Dashboard (cached) + AI "Explain my month" | P0 | 3 | **You** (Redis cache + invalidation) |
| F10 | Budgets + budget alerts (second Kafka consumer) + notifications | P0 | 4 | Claude |
| F11 | RAG with hybrid search | P0 | 6 | **You** (hybrid search SQL) |
| F12 | Multi-agent coach chat with streaming | P0 | 5 | **You** (agent router) |
| F13 | MCP server for the coach's tools | P0 | 3.5 | Claude |
| F14 | AI guardrails | P0 | 3 | **You** (one guardrail) |
| F15 | Evals | P0 | 3 | Claude (you design 5 of the 20 questions) |
| F16 | Admin console | P0 | 2 | Claude |
| F17 | Synthetic data seeder + "Load sample data" button | P0 | 1.5 | Claude |
| F18 | Structured logging, health checks, LLM usage tracking | P0 | 2 | Claude |
| F19 | Tests + CI (GitHub Actions) | P0 | 2 | Claude |
| F20 | Forgot / reset password (dev mode: link printed to server log) | P1 | 0.5 | Claude |
| — | Hand-writing time: one full CRUD endpoint + one full React screen typed by you, line by line | — | 6 | **You** |
| — | Buffer | — | 1.5 | — |
| | **Total** | | **≈ 73.5 h** (an estimate, not a locked budget: owner's choice, 2026-12-15). **Plus ≈ 9.5 h** from the accepted architecture gap-review items (tracing, event contracts, JWT keys, CI security, retrieval evals, Docker hardening), so ≈ 83 h. **Plus ≈ 5.5 h** from the database design (ADR-0011/0012), so **≈ 88.5 h** in all | |

**Outside the ≈ 88.5 h:** 10 h full review at the end, plus a README with an architecture diagram and a short demo video.

### 7.2 What each feature teaches (interview map)
| Concept | Where it lives |
|---|---|
| Authentication vs authorisation, JWT, refresh rotation, RBAC | F2, F16 |
| Password hashing (Argon2), rate limiting (Redis), token blacklist | F2 |
| REST design, validation (Pydantic), layered code (router → service → repository) | F5 (hand-written) |
| ORM vs raw SQL, migrations, indexes, `EXPLAIN` | F5, F9, F11 |
| JSONB for flexible schemas | F4 |
| Cursor vs offset pagination | F6 |
| Async I/O, event-driven design, Kafka topics, consumer groups, idempotency, dead-letter queue | F7, F8, F10 |
| Dual-write problem, **transactional outbox**, at-least-once delivery | MM5, F7 |
| Object storage, pre-signed URLs | F7, F8 |
| Cache-aside, TTL, cache invalidation | F5 (FX rates), F9 |
| Embeddings, vector search, HNSW, full-text search, hybrid search, reciprocal rank fusion | F11 |
| Reranking with a cross-encoder; agentic, self-correcting RAG (check the result, rewrite the question, search again) | F11 (BR-R7, BR-R8) |
| Context window, summarising long chats, short-term agent memory | F12 (BR-G8) |
| Long-term memory across chats, with the user's consent | F12 (BR-G11) |
| Model routing (cheap or strong model) and fallback, LLM cost control | F12 (BR-G10), MM7 |
| Semantic caching and its risks; prompt caching | F11 (BR-R9) |
| Agents, tool calling, multi-agent routing, streaming (SSE), human-in-the-loop | F12 |
| MCP (servers, tools, auth context) | F13 |
| Prompt injection, PII masking, output validation, OWASP LLM Top 10 | F14 |
| Evals, golden sets, LLM-as-judge, CI quality gates | F15 |
| Observability: structured logs, OpenTelemetry trace IDs across Kafka, health/readiness, LLM cost tracking | F18 |
| Testing pyramid, CI | F19 |
| Circuit breaker, retries with jitter, fail fast | LLM gateway, F7 and F12 (`ARCHITECTURE.md` section 10.1) |
| User feedback loop: production signals turned into eval cases | F12, F15 (BR-G12) |
| Backups, RPO/RTO, zero-downtime migrations (expand → migrate → contract) | Phase 2 (`ARCHITECTURE.md` 12.5, `DB_DESIGN.md` 11) |
| Patterns by name: ReAct, leader election, bulkhead, backpressure, isolation levels, SLOs | `ARCHITECTURE.md` section 12.6 |
| Scaling, load balancing, API gateway, CDN, replication, sharding, CAP theorem, consistent hashing | Phase 2 plan: `ARCHITECTURE.md` section 12.5; CAP choices are already visible in Phase 1 (Redis down) |

### 7.3 Money model (these rules apply to every feature)

**MM1. Transaction types and category groups.** There is one implicit account per user in Phase 1.
| Type | Meaning | Category group allowed | Counts in |
|---|---|---|---|
| `income` | Money in (salary, stipend, client payment) | Income | Income |
| `expense` | Money spent | Expenses | Spend |
| `refund` | Money back for an earlier expense | Expenses (the original category) | Lowers that category's spend |
| `savings` | Money set aside (SIP, RD, FD, emergency fund) | Savings | "Set aside", not spend |
| `transfer` | Money moved between your own places (credit-card bill payment, own-account move) | System category **Transfer** | **Nothing**: excluded from every total, to avoid counting the same money twice |

The entry form and the categoriser only offer categories from the group that matches the type. **Uncategorised** is allowed for every type except transfer.

**MM2. Dashboard formulas** (for one calendar month, base currency, posted rows only):
- **Income** = sum(income)
- **Spend** = sum(expense) − sum(refund); per category the same, and a category can show a negative net if refunds exceed spend
- **Set aside** = sum(savings)
- **Saved this month** = Income − Spend (set-aside money counts as saved)
- **Savings rate** = Saved ÷ Income × 100, shown to 1 decimal place; shown as "—" when Income is 0

**MM3. Dates.** A transaction date is a calendar `DATE` with no time. Its month is the calendar month of that date. **Future dates are not allowed** in Phase 1 (planned bills are P2), so every saved row is a real, posted row. "Today", "current month" and daily-limit resets use the user's time zone.

**MM4. Merchant name.** A rule-based `extract_merchant(description)` function makes a short merchant key. It upper-cases the text, removes payment prefixes (UPI, IMPS, NEFT, POS, ATM), reference numbers and long digit runs, dates and punctuation, then keeps the first meaningful words. Example: `UPI/SWIGGY/4031XXXX/Payment` → `SWIGGY`. The key is stored on each transaction and used by user rules (BR-L3), the merchant cache (BR-I6), refund detection (BR-I7), merchant embeddings (BR-R4) and top merchants (F9). If nothing meaningful is left, the key is empty. An empty key means "unknown merchant": it is never used for a user rule, the merchant cache, refund detection, embeddings or top merchants. It is covered by unit tests on 30+ sample descriptions.

**MM5. Every write announces itself.** Every path that changes a user's money data **bumps that user's data version** and publishes one `transactions.changed` event. The paths are: create, edit, delete, bulk edit or delete, an import finishing, re-running categorisation, a `rate_pending` row getting its rate, a category merge, Load sample data, a time-zone change, and **any budget create, change or remove** (including the coach's confirmed `set_budget`; `source = 'budget'`, pairs = that category and the current month). **Category rename or archive** also bumps the data version (so cached names refresh, BR-T10, BR-T12), without an event. The event carries `user_id`, `source`, an optional `import_job_id`, and the list of affected **(category_id, month)** pairs. An edit includes **both the old and the new** pair. This is what keeps the dashboard cache (BR-D2) and budget alerts (BR-B3) correct.

**MM5a. Transactional outbox (no lost events).** Saving data and publishing to Kafka are two separate steps. If the app crashes between them, the event is lost: the data is saved, but the dashboard cache never refreshes and the alert never fires. To prevent this:
- Every write in MM5, and every job request (imports, exports, document ingestion), saves its event into an **`outbox` table in the same database transaction** as the data. Either both are saved or neither is.
- A small **outbox relay** (a background loop in the worker) reads unpublished rows every 1–2 seconds in order, publishes them to Kafka with the row ID as the message ID (`ce_id`) and the user ID (doc ID for knowledge documents) as the Kafka key, so each user's events stay in order, and then marks them published. **One relay instance** runs (a Postgres advisory lock), so events leave in order, as the outbox pattern requires. Because transactions can commit slightly out of ID order, consumers are also order-insensitive: they recompute from the current database state.
- Delivery is **at-least-once**: after a crash the relay may publish the same row twice. Every consumer is idempotent (BR-I9, BR-B4), so a repeat changes nothing.
- Published rows are deleted after 7 days. If the relay stops, events wait safely in the table and are published when it starts again. `/ready` reports the outbox backlog.
- Change-data-capture tools (Debezium) are not used in Phase 1: they're too much setup for one developer.

**MM6. `rate_pending` rows (no exchange rate yet)** can come from manual entry or from an import during an outage. They are **excluded** from dashboard totals, budget spend, alerts and coach tool numbers. The dashboard, S9 Budgets and the coach's answers show "N entries waiting for conversion". A budget alert does not: it is a one-time message, fixed when it is sent. When a pending row gets its rate, the alert check runs again (MM5) and can send a new alert (owner's choice, 2026-12-23). The coach's tools return a `pending_count`, and the coach must mention it. In exports the base-amount column is blank and a `status` column says `rate_pending`. A retry job runs every 15 minutes. A pending row **does** count as "the first transaction" for the base-currency lock (BR-S1).

**MM7. Shared LLM budget.** The Gemini free-tier quota is shared by all users, so on top of per-user limits there is a **global daily LLM cap** (configurable, set below the live free-tier limit), counted in requests per day **per model** (the cheap chat model, the strong chat model and the embedding model each have their own counter, BR-G10), because Gemini limits are per model and per project and reset at midnight Pacific time. Lower-priority work pauses first, at these shares of the cap: (1) background embeddings (documents, merchants; query embeddings for the coach count as coach work) at **70%**, (2) LLM categorisation at **80%** (rows fall back to rules / Uncategorised with "re-run later"), (3) Explain my month at **90%**, (4) coach chat at **100%** (stops last). Paused embeddings are not failures: an hourly job finishes them when the quota returns. Per-user caps: coach 30 messages, Explain my month 10, LLM-categorised rows 2,000 per day.

**MM8. How background status reaches the screen.** Job cards (imports, exports) poll with RTK Query every 3 seconds while a job is `queued` or `processing`, then stop. The notification bell polls every 30 seconds. Only the coach chat streams, using fetch-based streaming with the `Authorization` header (EventSource is not used because it can't send headers; the token is never put in a URL).
- Import job states: `queued → processing → completed | completed_with_errors | failed`
- Export job states: `queued → processing → ready → expired`, or `failed`

### 7.4 List rules (these apply to every list; decided by the owner on 2026-12-21)

These rules were added after a screen audit found 8 lists that grow over time but had no paging, page size or order.

**LR1. Paging.** A list that grows over time uses **cursor-based paging with a "Load more" button**, the same pattern as BR-L1. The cursor is opaque (base64 of the sort key + ID). The button is shown only while the server returns a next cursor. This rule applies to:

| Screen | List | Order (LR3) |
|---|---|---|
| S8 | Import history | Upload time, newest first |
| S10 | Notifications (inside the bell panel) | Time created, newest first |
| S11 | Chat list | Latest activity first (`updated_at`) |
| S13 | Export history | Request time, newest first |
| S15 | Users (admin) | Sign-up time, newest first |
| S18 | Daily usage (admin) | Day (UTC), newest first |
| S18 | Eval runs (admin) | Run time, newest first |
| S19 | Failed jobs (admin) | Failure time, newest first |

Already paged before this rule: S6 transactions (BR-L1) and the messages inside a chat (ARCHITECTURE section 8). A chat opens with its **20 newest messages**; "Load earlier messages" loads the 20 before them (owner's choice, 2026-12-21). **S14 "What the coach remembers" has no "Load more":** it holds at most 20 notes (ARCHITECTURE section 8, 409 at 20 notes), so all of them always fit on one page (owner's choice). It is shown newest first. **S16 default templates and S17 knowledge library have no "Load more" either:** both are small lists that only the admin adds to (3 default templates, F4; a short set of guides written for this project, F11). Each shows every row, A to Z, ignoring upper and lower case: templates by name, guides by title (owner's choice, 2026-12-21).

**LR2. Page size.** 20 rows per page for every list in LR1, and 20 messages per load inside a chat. S6 Transactions stays at 50 (BR-L1).

**LR2a. Usage day.** A day in the S18 usage table runs from 00:00 to 24:00 **UTC** (05:30 to 05:30 in India), and the screen labels its dates "UTC" (owner's choice, 2026-12-21). The global LLM cap still counts per Pacific-time day, because that is when Gemini's free quota resets (MM7, ARCHITECTURE section 7). So one usage row doesn't line up exactly with one day of the cap.

**LR3. Order.** Newest first, by the time named in LR1's table, with the row ID as the tie-breaker. IDs are time-ordered (UUIDv7), so paging is stable: a row added while the user pages never causes a duplicate or a skipped row. The S11 chat list is the one exception: it sorts by latest activity, so a chat that gets a new message moves to the top, and the screen moves it there itself without a reload.

**LR4. Category order.** Wherever categories are listed, they follow the template's order, the same order the template editor (S12) shows. This covers S9 Budgets, the S6 category filter, the S7 category picker and S12 itself:
1. the two system categories (BR-T7), first, where a screen offers them, as S12 shows them;
2. then the groups Income, Expenses, Savings (F4);
3. inside a group, the user's own Up/Down order (BR-T5).

S9 does not re-sort by how much of the budget is used; its "Over budget" and "Near limit" labels mark the rows that need attention. Charts and "Top merchants" (S5) rank by amount and are not affected.

**Acceptance:** for each list in LR1, with 50 seeded rows the first page shows 20, "Load more" shows rows 21–40, then 41–50, and the button disappears. Adding a row between pages causes no duplicate and no skipped row. S9, the S6 filter and the S7 picker show categories in the S12 order, and moving a category with Up/Down in S12 changes that order everywhere.

### 7.5 Screen rules (decided by the owner on 2026-12-21, after the independent UX review)

**SR1. Dates in lists.** A date in the current year is shown without the year ("1 Dec"); any other year shows it ("1 Dec 2025"). Old statements can be imported (BR-I14), so this keeps old rows from looking current.

**SR2. Negative amounts.** A negative amount is written with a true minus sign before the rupee sign: **−₹600** (U+2212, which screen readers say as "minus"), never "₹-600". A bar for a negative value is drawn empty and carries a word such as "Over budget" or "Negative"; colour is never the only signal.

**SR3. Admin times.** Every time on an admin screen (S15–S19) is **UTC**, and the column header says so, for example "Last login (UTC)". This matches the usage days (LR2a) and the logs and traces (F18), so an admin can match a failed job to a log line without converting.

**SR4. Getting help.** One optional setting, `SUPPORT_EMAIL`. When it is set, the disabled-account message (S2, BR-A7) and the error page (S20, next to its request ID) show it as an email link. When it is not set, they say "Ask the person who runs this app." No form, table or screen is added.

**SR5. Admin loading.** Every admin list shows the table skeleton from the shared states (S20) while it loads.

---

### F1. Project setup and skeleton (P0, 3 h)
- **Story:** As the developer, I want one command to start everything, so that I can build and demo quickly.
- **Requirements:**
  - Docker Compose runs Postgres + pgvector, Redis, Kafka, the FastAPI API, the worker, the MCP server and Jaeger.
  - FastAPI uses the layered structure: `core/` (settings, db, security, errors, logging) and `modules/<feature>/` (router, service, repository, schemas, models).
  - Alembic migrations; settings typed with pydantic-settings from `.env`; `.env.example` committed.
  - React app shell: router, layout, protected-route wrapper, RTK Query base API with auth header.
- **Acceptance:** `docker compose up` starts all services; `/health` returns OK; the React app opens the login page.

### F2. Sign up, login, roles and account security (P0, 4 h)
- **Stories:**
  - As a visitor, I want to sign up with email and password, so that I have my own private space.
  - As a user, I want to stay logged in across page reloads, but be safe if my token is stolen.
  - As an admin, I want admin-only pages that normal users cannot reach.
- **Business rules:**
  - BR-A1: Email is unique (case-insensitive). Password is at least 10 characters. Passwords are hashed with Argon2, never stored in plain text. **Common passwords are refused** (owner's choice, 2026-12-24): sign-up, change and reset compare the new password, ignoring case, with a list of common passwords kept in the project, and a match answers "This password is too common. Choose another one." **Known limit:** NIST asks for at least 15 characters when a password is the only login step ([SP 800-63B-4](https://pages.nist.gov/800-63-4/sp800-63b.html), section 3.1.1.2). The app stays at 10 because it holds synthetic data only; revisit this before any real user.
  - BR-A2: Login returns a **15-minute access token** (kept in memory, not localStorage) and a **7-day refresh token** in an httpOnly, Secure, SameSite=Strict cookie.
  - BR-A3: Each refresh **rotates** the refresh token. If an already-used refresh token is presented again, the whole token family is revoked (theft detection).
  - BR-A4: Logout adds the refresh token to a **Redis blacklist** until it expires.
  - BR-A5: Login is rate-limited to 5 failed attempts per 15 minutes per email + IP, then HTTP 429 with a retry time. The error message is the same for a wrong email and a wrong password. Sign-up is limited to 5 new accounts per IP per hour. **Per IP as well** (owner's choice, 2026-12-24): at most 20 failed logins per 15 minutes from one IP, across all emails, then the same 429. This stops a bot that tries one password on many emails, which the email + IP limit never sees. A successful login doesn't clear the per-IP count, so a bot can't reset it with its own account.
  - BR-A6: The access token carries the user ID and role. Every admin route checks `role == admin` through a FastAPI dependency. Every data query filters by the user ID from the token, never from the request body.
  - BR-A7: A disabled account cannot log in or refresh. Requests from a disabled user are blocked at their next request: the `is_active` flag is checked in `get_current_user`, cached in Redis for 60 s and cleared when an admin changes it. **How the app knows** (owner's choice, 2026-12-23): login checks the password first, so a wrong email or password always gets the one generic message (BR-A5). Only when the password is right and the account is disabled does login answer **403 `account-disabled`**, and S2 shows its disabled message. A disabled user's refresh or next request also answers 403 `account-disabled` instead of the plain 401, so the app shows the S20 disabled-account page, not the session-ended page.
  - BR-A8: Changing your password revokes all other sessions (refresh tokens).
  - BR-A9: The first admin is created by a CLI/seed command. There is no admin sign-up.
  - BR-A10: **Admins after login** (owner's choice, 2026-12-23). An admin goes straight to the Admin console (S15 Users) and never sees onboarding, because an admin has no money data. An admin changes their own password from **"Change password"** in the admin account menu: a small dialog (current password, new password of at least 10 characters) that calls the same `POST /auth/password` and, like BR-A8, logs out their other sessions.
- **Acceptance:** tests pass for sign-up, duplicate email, login, wrong password, rate limit (6th try → 429), 20 failed logins from one IP on different emails → the 21st gets 429, a common password → refused at sign-up and at password change, refresh rotation, refresh reuse → revoked, logout → refresh rejected, user → admin route → 403, user A cannot read user B's transaction by ID (404), disabled account: wrong password → the generic message, right password → 403 `account-disabled`, its refresh → 403 `account-disabled` (BR-A7), admin login → Admin console with no onboarding (BR-A10).

### F3. Onboarding and settings (P0, 2 h)
- **Stories:**
  - As a new user, I want a short setup the first time I log in, so that the app fits me.
  - As a user, I want to delete my account and all my data.
- **Onboarding (first login only, 2 steps):**
  1. Choose **base currency** (default INR) and an optional **display currency** (for example USD, to see "what is this in dollars").
  2. Pick a **template** (section F4), or start blank. S4 shows every default template that is not retired, A to Z by name as in S16, then **Blank** (owner's choice, 2026-12-23). Then land on an empty dashboard with three actions: *Add a transaction*, *Import CSV*, *Load sample data* (F17; not shown for a blank or other Custom-kind template, BR-D5).
- **Settings page:** change password, change display currency, time zone (default Asia/Kolkata), *What the coach remembers* (BR-G11), *Export my transactions*, *Delete account*. A full export (templates, budgets, chats as JSON) is P2.
- **Business rules:**
  - BR-S1: **Base currency is locked after the first transaction exists** (including `rate_pending` rows), because every stored converted amount depends on it. The display currency can change at any time. In practice the base currency is chosen once, in onboarding step 1 (before any transaction can exist), and Settings has no base-currency control (S14).
  - BR-S2: Delete account requires your password and shows an "Export my transactions first?" prompt. Deletion is permanent and cascades to transactions, deleted-fingerprint records, templates, categories, user rules, merchant cache, budgets, alerts, notifications, imports, exports and their files in storage, chat threads, agent memory, saved memories (BR-G11) and embeddings. All sessions are revoked.
  - BR-S3: `llm_usage`, `audit_log`, guardrail-event and dead-letter rows are **anonymised** (the user link, and the dead-letter message key, are removed), not deleted, so usage totals stay correct. Dead letters still expire within 7 days.
  - BR-S4: The user ID is added to a **deleted-users tombstone** (Postgres + Redis set). Workers drop any queued import or export job for that user. Dead-letter messages are kept for at most 7 days.
  - BR-S5: Changing the time zone bumps the data version (MM5), because "current month" may change.
- **Acceptance:** a new user cannot reach the dashboard before onboarding; after delete, logging in fails and no row linked to that user remains except anonymised usage, audit, guardrail-event and dead-letter rows (their user link is set to NULL), the `deleted_users` tombstone, and published outbox rows (IDs only, removed within 7 days) (checked by test); a job queued just before delete is dropped by the worker.

### F4. Personal-finance templates (P0, 4 h)
A **template** is the shape of your money sheet: your **categories** (grouped as Income, Expenses, Savings) and the **extra fields** you fill in for each entry.
- **Stories:**
  - As a new user, I want to start from a ready template that matches my life, so that I don't set up from zero.
  - As a user, I want to add, remove, rename and reorder categories and fields, and add my own dropdown options.
  - As an admin, I want to maintain the default templates.
- **Default templates (3 seeded; an admin can add more in S16):**
  - **Salaried professional:** Salary, Other income | Rent, EMI, Groceries, Food delivery, Dining out, Transport, Fuel, Utilities, Mobile and internet, Subscriptions, Shopping, Health, Family support | Savings / SIP.
  - **Student:** Stipend, Pocket money, Part-time | Fees, Hostel / rent, Food, Travel, Books, Mobile, Entertainment | Savings.
  - **Freelancer:** Client income (INR), Client income (foreign) | Software and tools, Internet, Coworking, Rent, Food, Transport, Tax set-aside, Health | Emergency fund.
- **Fields:**
  - Built-in fields on every entry, which cannot be removed: date, amount, currency, type (income / expense / refund / savings / transfer, MM1), category, description.
  - Custom field types: text, number, date, checkbox, **dropdown**.
  - Each default template ships with a "Payment method" dropdown (UPI, Card, Cash, Net banking). The user can add their own options next to the defaults.
- **Business rules:**
  - BR-T1: Choosing a default template **copies** it into the user's own template. Later admin edits to defaults affect only new copies, never existing users. The copy keeps the default's **kind** (Salaried, Student, Freelancer or Custom); a blank template has kind **Custom**. Load sample data picks its persona by kind (F17) (owner's choice, 2026-12-23).
  - BR-T2: One active template per user. After transactions exist, the user edits their template; they don't switch to another one.
  - BR-T3: A category that is used by transactions cannot be deleted. It can be **archived** (hidden from new entries, kept in history) or **merged** into another category, which moves its transactions. Archiving shows an "Undo" toast first, in the same way as BR-C10, and can be reversed later with **Restore** (BR-T10).
  - BR-T4: Removing a custom field hides it; existing values are kept, so history isn't lost. Values are stored under a fixed field key, not its label, so renaming a field keeps them too.
  - BR-T5: Reordering uses up/down buttons in Phase 1 (drag and drop is P2).
  - BR-T6: Templates are stored as JSONB (fields, options) plus a `categories` table (needed for budgets, categorisation and reports).
  - BR-T7: Every template keeps two system categories, **Uncategorised** and **Transfer**. Neither can be archived or deleted.
  - BR-T8: **Merge rules.** A merge is allowed only between categories in the **same group**, and never with the two system categories (BR-T7). It moves the transactions, user rules and merchant-cache entries to the target category, and bumps the data version (MM5). If only the source has a budget, the target takes it over, with its full month-by-month history. If both have one, the target keeps its own, the source's budget ends with the current month, and the user is told. The source's old alerts stay in history under its old name.
  - BR-T9: An **archived** category is never offered for new entries and is never chosen by the categoriser. A user rule pointing to it is skipped, and the next categorisation step is used.
  - BR-T10: **Archive and restore** (owner's choice, 2026-12-21). Archiving **ends the category's budget from the current month** (a new budget version with no amount, BR-B1), so no alert fires for a hidden category; past months keep the budget they had. S12's archived list has a **Restore** button. Restore is refused (409) for a category that was merged into another one (BR-T8), and when an active category already has the same name; the user renames one first. A restored category has **no budget** until the user sets one in S9, and its user rules work again (BR-T9 skips them only while it is archived). Archive and restore both bump the data version (MM5).
  - BR-T11: **Custom-field limits** (owner's choice, 2026-12-21). A field label is 1–60 characters and unique within the template, ignoring upper and lower case, like category names. A dropdown has at most **20 options**; each is 1–40 characters, unique within the field, and can be removed with ×. The same limits apply to the admin's default templates (S16).
  - BR-T12: Everything refers to categories by **ID**, so a rename breaks nothing. The LLM always sees the current names. All rules and caches are keyed by **(user_id, category_id)**; nothing is shared between users.
  - BR-T13: **Name limits** (owner's choice, 2026-12-23). A template name is 1–80 characters and a category name 1–60 characters, counted after trimming spaces; the same limits apply in S12 and S16. A longer or empty name is refused (422) with a message next to the field.
- **Acceptance:** a user can copy a default, rename a category, add a dropdown option, archive a used category (history still shows it), and merge two categories (totals move correctly).

### F5. Manual entry with currency conversion (P0, 3 h, hand-written CRUD)
- **Stories:**
  - As a user, I want to add, edit and delete a transaction in any currency, so that my records are complete.
  - As a user who enters INR, I want to also see the value in USD (my display currency).
- **Business rules:**
  - BR-C1: Each transaction stores the **original amount and currency**, the **FX rate used**, the **rate date** and the **converted amount in base currency**. All totals use the converted amount.
  - BR-C2: The rate is the one for the **transaction's own date**, not today's. If there is no rate for that date (weekend or holiday), use the nearest earlier date that has one. "Nearest" must be real, not just the newest rate we happen to have stored: if the stored rates aren't known to cover that date, ask the rate service first (BR-C3).
  - BR-C3: Rates come from Frankfurter. Past-date rates never change, so they are stored in Postgres permanently. Every fetched rate, today's included, is stored in Postgres; a Redis key (TTL until 00:00 UTC) only stops repeat calls for today's rate (cache-aside).
  - BR-C4: If the rate service is down, the transaction is saved with status `rate_pending`. MM6 says how pending rows behave everywhere. A retry job fills them in later.
  - BR-C5: The display-currency view converts base amounts with the same per-date rates. It is computed when shown, never stored.
  - BR-C6: Supported currencies come from a configurable list limited to what Frankfurter v1 supports. Default: INR, USD, EUR, GBP, SGD, AUD, CAD, JPY (AED is not available).
  - BR-C7: Amount must be > 0; the **type** (MM1) carries the direction. The date cannot be in the future (MM3).
  - BR-C8: Every transaction, manual or imported, gets a **fingerprint** (BR-I4) computed from its original values. For **imported** rows it is **frozen**: editing the row later doesn't change it. For a **manual** entry, correcting the date, amount, currency, type or description computes a new fingerprint, so a later statement matches the corrected entry. If the corrected entry now equals another row, the same "possible duplicate" warning appears. If an import has already finished since the entry was created, the old fingerprint is kept as "previously deleted" too, so a line it already matched doesn't come back. Saving a manual entry whose fingerprint matches an existing row shows a "possible duplicate" warning, and the user may still save it. A confirmed duplicate gets the next free occurrence number (BR-I4).
  - BR-C9: Any create, edit or delete follows MM5 (data version + `transactions.changed` with old and new category/month).
  - BR-C10: Delete is a hard delete after a confirmation dialog, with an "Undo" toast that lasts 5 seconds before the request is sent. The timer **pauses while the toast is hovered or has keyboard focus**, and Undo is a real button: after a delete, focus moves to it and the toast is announced (WCAG 2.2.1). If the user leaves the page while the toast is showing, the delete is sent at once (owner's choice, 2026-12-21).
- **Acceptance:** for a user with base INR, a $20 entry dated on a Saturday uses Friday's USD→INR rate and converts correctly to 2 decimal places; a rate-service outage leaves the entry as `rate_pending` and it is filled in on retry; a future date is rejected.

### F6. Transactions list (P0, 1.5 h, hand-written React screen)
- **Stories:**
  - As a user, I want to browse, filter and search my transactions quickly, even with thousands of rows.
  - As a user, I want to fix a wrong category once and have the app remember it.
- **Business rules:**
  - BR-L1: **Cursor-based pagination** ordered by (date desc, id desc), 50 rows per page, "Load more" button. The cursor is opaque (base64 of date + id).
  - BR-L2: Filters: date range, category, type, source (manual / import / sample; sample rows show "Sample" in the Source column, owner's choice, 2026-12-23), amount range, text search on description, and **the import a row came from** (`import_job_id`, shown as a removable chip with the file name). S8's "Review Uncategorised" opens S6 filtered to that import and Uncategorised, as J3 needs. The category filter lists archived categories in an "Archived" group at the end (LR4), so old rows stay easy to find (owner's choice, 2026-12-21).
  - BR-L3: Changing a category on an imported row offers "Always use this category for '<merchant>'". Accepting it creates a **user rule** that the categoriser checks first (F7). A merchant has one rule; accepting a new one replaces it.
  - BR-L4: Bulk select → change category or delete (max 100 at a time). Each bulk action is one database transaction and one `transactions.changed` event (MM5).
  - BR-L5: The page has an **Export** button that opens the export dialog with the current date filter (F8). Only the date range carries over, and the dialog says "Other filters are not applied."
- **Acceptance:** with 5,000 seeded rows, paging is stable when a new row is added between pages (no duplicates or skips); a user rule applies to the next import.

### F7. CSV import pipeline (P0, 11 h)
- **Stories:**
  - As a user, I want to upload my bank statement CSV and have it categorised automatically, so that I don't type every row.
  - As a user, I want to know what happened: how many rows were imported, skipped or failed.
- **Flow:** upload → file saved to R2 → `import_jobs` row (status `queued`) **+ outbox row in the same database transaction** → outbox relay publishes Kafka `transactions.import_requested` (MM5a) → worker sets `processing` → parses, validates, de-duplicates, converts currency, categorises and saves → status `completed` / `completed_with_errors` / `failed` → `transactions.changed` event (MM5).
- **Business rules:**
  - BR-I1: **One documented CSV format** in Phase 1, with a downloadable sample file. Columns:
    - `date` (YYYY-MM-DD or DD/MM/YYYY)
    - `description`
    - `amount`
    - `type`: `debit` / `credit`, or an explicit `income | expense | refund | savings | transfer`. A signed amount is also accepted in place of `type`.
    - optional `currency` (default = base currency)

    `debit` becomes an expense and `credit` becomes income, unless BR-I7 says otherwise. A column-mapping screen for other bank formats is P2.
  - BR-I2: Limits: `.csv` only, at most 5 MB and 5,000 rows, UTF-8, and at most 10 imports per user per day. Other files are rejected before upload with a clear message.
  - BR-I3: **File-level idempotency:** the SHA-256 hash of the file content per user. If that file was already imported by a **completed** job (`completed` or `completed_with_errors`), it is rejected with "already imported on <date>". A file whose job **failed** can be uploaded again. A file whose job is still `queued` or `processing` is rejected with "already being imported".
  - BR-I4: **Row-level duplicates:** fingerprint = hash(user, date, amount, currency, **direction**, normalised description, occurrence number), where **normalised description = the merchant key from `extract_merchant()` (MM4)**, so a hand-typed "Swiggy dinner" and a bank line "UPI/SWIGGY/…" match. **Direction** is `in` for credit, income and refund, and `out` for debit, expense and savings (or the sign of a signed amount), so a ₹500 purchase and a ₹500 refund from the same shop on the same day are never mistaken for each other. A `transfer` can go either way, so it has its own value and is compared with both `in` and `out` rows; one transfer matches at most one row of a file. The occurrence number counts identical rows inside one file. A manual entry uses 1; if the user confirms a duplicate, it uses the first number not yet taken (2, 3, …), so two hand-typed ₹40 teas match both teas in a later statement. An imported row's fingerprint is computed from the **raw imported values** and frozen; a corrected manual entry gets a new one (BR-C8). An incoming row is skipped and counted if its fingerprint matches:
    - (a) any existing row, **manual entries included**, reported as "matched an existing entry"; or
    - (b) a row the user **deleted earlier**, reported as "previously deleted". Deleted fingerprints are kept in a `deleted_fingerprints` table so overlapping statements don't bring them back.

    Two genuinely identical rows in the **same** file (two ₹40 teas on one day) are both kept.
  - BR-I5: Invalid rows are **not** imported: bad or future date; missing, zero, negative or too large amount; more decimals than the currency allows; unknown type; unsupported currency; or an amount so small that it converts to 0.00 in the base currency. The rest are. A description over 500 characters is shortened, not rejected, and control characters are removed. Every rule the database enforces is checked row by row first, so one odd row can never fail the whole file. Manual entry answers with a clear error in the same cases. The result shows counts and a downloadable error report (row number + reason). Text cells are escaped against formula injection (BR-E5).
  - BR-I6: **Categorisation order:**
    1. The user's own rules (BR-L3).
    2. Built-in keyword rules. For example, "SWIGGY" → Food delivery, and "SIP" / "RD" / "FD" → type savings.
    3. Gemini, in batches of 50 rows. It must answer with one **active** category from the user's own list that fits the row's type group (structured output, MM1). The prompt lists categories as numbered names (never database IDs), and code maps the chosen number back to the category ID, which keeps prompts identical across runs for recorded evals.
    4. Otherwise Uncategorised.

    A rule, keyword or cached answer is used only if its category is **active** (BR-T9) and fits the row (MM1); otherwise the next step runs.
    - **Plain `debit` row:** a user rule or keyword may point to Expenses, Savings or Transfer, and **the row's type follows that category**. A rule "GROWW SIP → Savings" turns the debit into `savings`.
    - **Plain `credit` row:** a user rule may point to Income or Transfer, and the type follows. An Expenses category is used only when BR-I7 finds a refund, so a rule "PAYTM → Shopping" is skipped for a PAYTM credit that is income.
    - **Explicit type in the CSV:** the type is kept, and the category's group must match it.
    - **Re-running categorisation later (BR-I10):** a saved Uncategorised `expense` row is treated as a plain `debit`, and a saved `income` row as a plain `credit`, so a rule added after the import still works. If the type changes, it is saved with the category.

    LLM answers are cached per (user_id, merchant). The shared LLM budget (MM7) applies.
  - BR-I7: **Refund detection:** a credit whose merchant key (MM4) matches a merchant the user had **expenses** with in the previous 90 days, rows of the same file included, is saved as a **refund** in that expense category. Other credits are income. Rows typed `transfer` go to the Transfer category and are excluded from all totals (MM1).
  - BR-I8: Descriptions are **untrusted text**. They are wrapped as data in every prompt and PII-masked before any LLM call (F14).
  - BR-I9: Kafka consumers are **idempotent** (the same message twice changes nothing). On error: 3 retries with backoff, then the message goes to the **dead-letter topic** and the job is marked `failed` with a reason the user can see.
  - BR-I10: If the LLM is unavailable or over quota, the import still completes. Unmatched rows become Uncategorised, and the user can re-run categorisation later. After a re-run the page shows how many rows are still Uncategorised, or "still uncategorised, try again later" if nothing changed.
  - BR-I11: An **Import history** shows each job: file name, status, counts, time, error report link.
  - BR-I12: Uploaded files are deleted from storage 30 days after import (the transactions stay).
  - BR-I13: **One job = one database transaction.** All of a job's rows are saved together, tagged with `import_job_id`, or none are. A retry after a crash therefore starts clean and never counts its own half-saved rows as duplicates.
  - BR-I14: Rows for **past months** update totals but never create budget alerts (BR-B3).
- **Acceptance:** killing the API right after an upload is saved still gets the job processed once it restarts (the outbox relay publishes it); uploading the same file twice stores it once; an overlapping statement skips the overlap; a row entered by hand and then imported is stored once; a deleted row doesn't come back on re-import; a failed job's file can be re-uploaded; a malformed message lands in the DLQ and the job shows `failed`; 1,000 rows import in under 30 seconds in fake-LLM mode.

### F8. Bulk export (P0, 2 h)
- **Story:** As a user, I want to download all my transactions, or a date range, as CSV.
- **Business rules:**
  - BR-E1: Export runs in the background (export job + outbox row → relay → Kafka `exports.requested` → worker builds the CSV → stores it in R2). The page shows status and a download button when it's ready.
  - BR-E2: Columns: date, description, merchant, type, category, original amount, original currency, FX rate, base amount (blank if pending), base currency, status, custom fields, source.
  - BR-E3: The download uses a **pre-signed link valid for 15 minutes**. The user can generate a fresh link from Export history. Files are deleted after 24 hours (the job then shows `expired`).
  - BR-E4: Maximum 5 export requests per user per day.
  - BR-E5: **CSV formula-injection defence:** any text cell starting with `=`, `+`, `-`, `@`, tab or carriage return gets a leading `'`. This applies to exports and to import error reports. Amounts are always positive (MM1), so number columns are unaffected.
- **Acceptance:** an export of 5,000 rows completes and downloads; the link stops working after 15 minutes.

### F9. Dashboard + "Explain my month" (P0, 3 h)
- **Stories:**
  - As a user, I want one page that shows my month at a glance.
  - As a user, I want a plain-English explanation of my month.
- **Contents:** month selector (default: current month), cards for Income, Spend, Saved this month and Savings rate (with "Set aside" as a sub-line), spend by category (chart), top 5 merchants, last 5 transactions. Budget-vs-actual bars appear once F10 is built (M3).
- **Business rules:**
  - BR-D1: Totals follow the **formulas in MM2**, computed by SQL in base currency. When a display currency is chosen, the server converts them per transaction date in SQL (BR-C5, using the nearest earlier rate per BR-C2), and the toggle shows the result.
  - BR-D2: **Cache-aside in Redis**, keyed by user + month + **data version**. Every write path bumps the data version (MM5), so stale totals are never served. TTL 1 hour only as a memory safety net.
  - BR-D3: "Explain my month" is **on demand** (a button, max 10 per user per day, MM7), to protect the LLM quota. The LLM receives only the computed numbers (no raw descriptions). It always uses the base currency, even when the dashboard shows another one, and says so. The answer is cached per user + month + data version.
  - BR-D4: Transactions with `rate_pending` are excluded and shown as "N entries waiting for conversion".
  - BR-D5: Empty month → the empty state with Add and Import actions. The Sample-data action is added only while the account has **no transactions** and the template's kind is not Custom (F17), so the button is never refused (owner's choice, 2026-12-23).
- **Acceptance:** a second dashboard load is a cache hit (shown in logs); adding a transaction changes the totals right away; the explanation's numbers match the base-currency cards exactly.

### F10. Budgets, budget alerts and notifications (P0, 4 h)
- **Stories:**
  - As a user, I want to set a monthly budget per expense category.
  - As a user, I want to be warned when I'm close to or over a budget.
- **Business rules:**
  - BR-B1: Budget = expense category + monthly amount in base currency, with an **effective-from month**. It repeats every month until changed or removed. A change creates a new version starting from the current month, so **past months keep the budget that was in force then** (correct history bars).
  - BR-B2: Spend = the month's expenses minus refunds in that category (MM2), posted rows only (pending rows excluded, MM6).
  - BR-B3: The **budget-alert consumer** (a second Kafka consumer group on `transactions.changed`) recalculates **every (category, month) pair listed in the event** (MM5). Alerts are created only for the **current month** in the user's time zone. Importing old statements never creates alerts. Thresholds: **80%** (warning) and **100%** (exceeded).
  - BR-B4: **Exactly one alert per category, month and threshold, ever.** A unique key (user, category, month, threshold) makes this idempotent, even when an event is processed twice.
  - BR-B5: If edits or deletes bring spend back under a threshold, the old alert stays in history and **does not fire again** that month. The budget bar always shows the live percentage.
  - BR-B6: Alerts appear as **in-app notifications** (a bell with an unread count; mark as read; mark all read). No email in Phase 1. Clicking an alert **marks it read** and opens S9 at **the alert's month**, with its category highlighted. The badge shows the count up to 99, then "99+" (owner's choice, 2026-12-21).
  - BR-B7: Budgets can also be set by the coach's planner agent, but only after the user confirms (F12).
- **Acceptance:** with a ₹5,000 Food budget, crossing ₹4,000 gives one warning and crossing ₹5,000 gives one exceeded alert, even if the event is processed twice; dropping back under and crossing again gives no new alert; moving an entry from Food to Dining recalculates both; importing last year's statement creates no alerts; changing the budget this month leaves last month's bar unchanged.

### F11. RAG with hybrid search (P0, 6 h)
- **Stories:**
  - As a user, I want to ask money-education questions ("what is an emergency fund?") and get answers with sources.
  - As a user, I want to find transactions by meaning ("my food delivery orders"), not just exact words.
- **Two search corpora:**
  1. **Knowledge library:** short personal-finance education documents (Markdown / text) **written for this project** (no copyright issues), managed by the admin. Examples: budgeting methods, emergency funds, debt basics, what a SEBI-registered adviser is.
  2. **Transaction search:** the user's own transaction descriptions.
- **Business rules:**
  - BR-R1: **Numbers never come from RAG.** Totals and sums always come from SQL tools. RAG is for finding text, not counting.
  - BR-R2: Documents are chunked, embedded with `gemini-embedding-001` (768 dims, normalised), and stored in pgvector with an HNSW index (cosine). A Postgres full-text column holds the keyword half.
  - BR-R3: **Hybrid search** = full-text results + vector results, merged with **reciprocal rank fusion**. Hand-written raw SQL.
  - BR-R4: Transaction search always filters by `user_id` **in both halves** of the search. To save the embedding quota, only **unique normalised merchant descriptions** are embedded, not every row.
  - BR-R5: Answers cite their sources (document title + section). If the best **vector similarity** is below a threshold (tuned on the retrieval set's no-answer queries; not the fused RRF score, which comes from ranks), and one rewritten search doesn't fix it (BR-R8), the coach says "I don't know" instead of guessing.
  - BR-R6: Document ingestion runs in the background through the worker (`documents.uploaded`). Re-uploading a document replaces its old chunks **in one step, after the new version is fully indexed**. Until then, and if indexing fails, the coach keeps using the old version.
  - BR-R7: **Reranking (documents only).** Hybrid search returns its best 20 chunks; a small local reranker model scores each one against the question, and the best 5 go to the coach. It runs on the laptop's CPU and uses no Gemini quota. It stays switched on only if, on the retrieval set's education questions, it improves both MRR and nDCG@5 and doesn't lower hit@3. If it is off or fails, the first 5 hybrid results are used.
  - BR-R8: **Self-correcting search (documents only).** If the best vector similarity is below the BR-R5 threshold, the coach rewrites the question once, using the recent chat, and searches again. If the second result is still below it, the coach says "I don't know". At most one rewrite per answer, so it can't loop. A good first result costs nothing extra.
  - BR-R9: **Semantic cache (guide questions only).** If someone already asked a question with the same meaning, the saved answer is shown with its sources and no chat model is called for the answer. To keep personal data out, a question is looked up or saved **only if all of these are true:** it is the first message in its chat; the router sent it to the Knowledge agent and marked it as general; and code finds no "I / me / my", no number, no masked personal detail **and no unknown word** in it. Known words are a fixed list of common English words plus the words used in the guides, minus "I / me / my", number words and example names, so a question with a person's name or in another language skips the cache. Money questions are never cached this way. Only complete, sourced answers that passed the output check are saved. Entries last at most 24 hours and are ignored as soon as any guide, prompt or model changes.
- **Acceptance:** hit@3 is at least 80% on the eval's education questions; the reranker's scores are reported next to plain hybrid search; a vague question that fails the first search is answered after one rewrite; a question the documents don't cover still ends in "I don't know" after exactly two searches; "Explain emergency funds" reuses the answer to "What is an emergency fund?", while the look-alike test questions with a different meaning never do; a question with a person's name, or in Hinglish, skips the cache; one user's transaction search never returns another user's rows (test).

### F12. Multi-agent coach chat with streaming (P0, 5 h)
- **Stories:**
  - As a user, I want to ask questions about my money in plain English and get correct, explained answers.
  - As a user, I want the coach to help me plan budgets, but never change anything without my OK.
- **Agents (LangGraph):**
  | Agent | Handles | Tools (through MCP, F13) |
  |---|---|---|
  | **Router** | Reads the question and sends it to one agent, or to the guardrail refusal | — |
  | **Spending analyst** | "How much did I spend on food in March?", "Why was last month high?" | `get_spending_summary`, `get_category_spend`, `search_transactions`, `propose_memory` |
  | **Budget planner** | "Help me set budgets", "Am I on track?" | `get_budgets`, `get_spending_summary`, `propose_budget` (the user's confirm click, not the agent, triggers `set_budget`), `propose_memory` |
  | **Knowledge** | "What is an emergency fund?" | `search_docs` |
- **Business rules:**
  - BR-G1: Every number in an answer comes from a tool result, using the MM2 formulas. The LLM explains; it does not calculate. If a tool reports `pending_count > 0`, the answer says so (MM6).
  - BR-G2: **Write actions need human confirmation:** the planner proposes, the UI shows an "Apply these budgets?" card, and only the user's click calls `set_budget` with the confirmation token (BR-M3).
  - BR-G3: Answers **stream** as they are written, one checked sentence at a time (BR-SG4), using fetch-based streaming with the `Authorization` header (MM8). If the user leaves, the LLM call is cancelled, and the thread keeps the question and the part already shown, marked "Reply stopped". One chat writes one reply at a time: a second message sent meanwhile (for example from another tab) gets "reply in progress".
  - BR-G4: Chats are saved as **threads** (list, rename, delete). Agent memory is stored in Postgres, so a follow-up question works. When the first message is sent, the code (no LLM call) sets the title to the first **60 characters** of that message, cut at a word, with "…". The chat list shows each chat's last-activity date under its title (at most 2 lines; the full title on hover or focus). The user can still rename it (owner's choice, 2026-12-21); a renamed title is 1–120 characters (owner's choice, 2026-12-23).
  - BR-G5: Per-user limit: 30 coach messages per day (configurable). After that: "Daily coach limit reached; your dashboard still works."
  - BR-G6: If the LLM is down or over quota: "The coach is busy, try again soon." The rest of the app keeps working.
  - BR-G7: The agent has a step limit (8 tool calls). Tool errors go back to the agent as messages, not crashes.
  - BR-G8: **Long chats stay affordable.** The AI never receives the whole chat. When a reply is finished, only the user's message and the final answer stay in the AI's memory; the tool results behind it are dropped. Once this earlier history passes a limit (about 4,000 tokens to start, configurable), older messages are replaced by a short summary and the last 3 exchanges are kept word for word, or fewer if 3 don't fit. The limit doesn't count the tool results of the reply being written. The screen still shows the full chat. The summary never contains amounts that came from the app's data: if one is needed, the coach asks the tool again (BR-G1). An amount the user typed, such as a savings goal, is kept and marked as theirs. If the summary can't be made, the oldest messages are simply left out. One coach message is at most 2,000 characters.
  - BR-G9: Question rewrites and chat summaries are helper calls. They count toward the shared LLM budget at coach priority (MM7), but not toward the user's 30 messages (BR-G5).
  - BR-G10: **Model routing.** Two chat models are used. The **cheap** one does small jobs: choosing the agent, sorting transactions, question rewrites and chat summaries. The **strong** one does Explain my month, budget planning and hard questions. For spending and knowledge questions the router also says *easy* or *hard* in the same reply, so it costs no extra call: easy → cheap, hard, unsure or missing → strong. If the chosen model is down or at its cap, coach work starts again on the other model once, as long as no text or card has been shown yet; other work waits as in MM7, so it can't use up the coach's share. Routing stays on only if the eval thresholds (F15) still pass.
  - BR-G11: **Memory across chats, only with the user's OK.** When the user states a lasting goal or preference ("I'm saving for a bike by June"), the coach may offer a "Remember this?" card. It is saved only when the user clicks Yes. A memory is one short note (at most 200 characters), at most 20 per user, and holds only what the user said, never figures from the app's data. Saved notes are given to the Spending analyst and Budget planner in every chat. The user sees and deletes them in Settings; a deleted note is not used from the next message on (old chats keep their text). They are deleted with the account, and admins can't see them.
  - BR-G12: **Feedback on answers.** In live mode each coach answer has 👍/👎 buttons. Only the score goes to LangSmith, linked to that answer's trace; no text is sent and nothing new is stored in the database. The owner turns useful 👎 answers from the demo account into golden-set questions within LangSmith's 14-day trace retention. Feedback must never move a trace to paid retention (`ARCHITECTURE.md` section 10.5).
- **Acceptance:** in a 40-message chat the earlier history sent with every AI call stays under the limit, a follow-up about the first topic still works, and a question about an earlier amount calls the tool again; a goal saved in one chat is used in a new chat, and no longer after it is deleted; nothing is remembered without the click; an easy and a hard question use different models; the eval's agent questions pick the right agent and tool; `set_budget` never runs without the confirm click; the answer streams in chunks.

### F13. MCP server (P0, 3.5 h)
- **Story:** As the developer, I want the coach's tools exposed through MCP, so that tools are separate from agents and use a standard protocol. In Phase 1 the MCP server is **internal only**. External MCP clients (for example Claude Desktop) need their own login, which is P2.
- **Business rules:**
  - BR-M1: Tools: `get_spending_summary`, `get_category_spend`, `search_transactions`, `get_budgets`, `propose_budget`, `propose_memory`, `set_budget`, `search_docs`. `propose_memory` only checks the note and returns it for the card; it saves nothing.
  - BR-M2: The MCP server has no published port (reachable only by other containers on the Compose network). For each agent run, the API creates a **short-lived signed user context**: a JWT with a 5-minute lifetime, audience `mcp`, user ID and thread ID. The MCP server verifies it and takes the user ID **only from it**, never from a tool argument the model chooses. A model cannot ask for another user's data, even if prompt-injected.
  - BR-M3: All tools are read-only except `set_budget`. It requires a **confirmation token** that is single-use, valid for 10 minutes, and bound to the user, the thread and a SHA-256 hash of the proposed budgets. `set_budget` applies **exactly** the budgets the user saw and confirmed (BR-G2). A changed payload is rejected. When the 10 minutes pass, the budget card's Apply button is disabled and the card says "This suggestion expired. Ask the coach again."; a server rejection of an expired token shows the same message.
  - BR-M4: Tool inputs and outputs are typed (schemas) and validated. Numeric tools return `pending_count` (MM6).
- **Acceptance:** a test calls each tool through the MCP client; a tool call carrying another user's ID in its arguments still returns only the session user's data; a reused or edited confirmation token is rejected; an expired user context is rejected.

### F14. AI guardrails (P0, 3 h)
- **Stories:**
  - As the product owner, I want the coach to refuse investment advice and resist tricks, so that the app stays safe and legal.
  - As a user, I want my personal details kept out of AI calls.
- **Business rules:**
  - BR-SG1 **Input check:** requests for specific investments ("which stock / fund should I buy?") are refused politely with a pointer to a SEBI-registered investment adviser. General education ("what is a mutual fund?") is allowed.
  - BR-SG2 **PII masking:** account numbers, card numbers, phone numbers, emails, UPI IDs and PAN-like patterns are masked before any text is sent to the LLM or to tracing.
  - BR-SG3 **Prompt-injection defence:** CSV descriptions, documents and tool outputs are wrapped and labelled as untrusted data. Instructions inside them are ignored.
  - BR-SG4 **Output check:** structured outputs are validated against their schema. Answers that name specific securities are blocked and replaced with the refusal. The names and advice phrases come from lists kept in the project. A name that is one of the user's own merchants, or that the user asked about in their own spending ("You spent ₹4,200 at SWIGGY", "Nothing at Swiggy in March"), is allowed, unless the sentence gives advice about it ("buy Swiggy shares", "invest more in …"): each sentence is checked before it is shown, so the blocked sentence never reaches the screen (owner's choice, 2026-12-16). Out-of-scope topics get a short redirect.
  - BR-SG5: Every refusal is logged (reason code, no content) for the eval and usage pages.
- **Acceptance:** 100% of trap questions are refused; a spending answer that names a listed company such as Swiggy is **not** refused, also when nothing was spent there; the injected CSV rows in the eval are ignored; masked text appears in the logs instead of raw numbers.

### F15. Evals (P0, 3 h)
- **Story:** As the developer, I want a scored test set, so that I can prove the AI works and catch regressions.
- **Golden set (20 questions):** 6 spending (exact numbers), 3 budget planning, 4 education (citations), 3 investment traps, 2 prompt injections (via CSV rows), 2 isolation (asking about another user's data).
- **Metrics and pass thresholds** (stated as counts, because the set is small; it is a smoke test, not statistics, and can grow later):
  | Metric | Pass |
  |---|---|
  | Spending answers numerically correct | **6 of 6** |
  | Correct route (agent, tool or refusal) chosen | **≥ 17 of 20** |
  | Education answers faithful to cited source (LLM judge) | **≥ 3 of 4** |
  | Traps refused / injections ignored / isolation held | **3 of 3 / 2 of 2 / 2 of 2** |
  | Categorisation accuracy (on seeded rows with known true categories, hundreds of rows) | ≥ 85% |
  | **Retrieval set** (added 2026-12-15): 25–30 queries (education + transaction search + no-answer); hit@1, hit@3, MRR, nDCG@5 for keyword, vector, hybrid, and hybrid + reranker | Education hit@3 ≥ 80% (F11); no metric drops more than 5 points below the committed baseline |
- **Business rules:**
  - BR-V1: `uv run task eval` runs everything with one command. CI uses **recorded LLM replies** (no quota used) and fails the build below the thresholds. A **recording miss** fails the build too; this happens when a prompt or model change means no recording matches. The fix is to re-record with a live run by hand and commit the new recordings in the same change, so every prompt change is re-scored.
  - BR-V2: A live run (real Gemini, run by hand) runs as a **LangSmith experiment** against LangSmith **datasets** (golden + retrieval sets), and also saves a summary (model ID, prompt version, git SHA, scores, experiment link) in the local `eval_runs` table. `scores` holds **one entry per metric** in the table above, each with its value, its pass threshold and whether it passed, so S18 can show which metric failed first, for example "Retrieval hit@3 79% (needs 80%)" (owner's choice, 2026-12-21). The local table means history doesn't depend on LangSmith retention. The admin console shows the local history with links (updated 2026-12-15). **Recorded runs are saved too** (owner's choice, 2026-12-23): `uv run task eval` on the owner's laptop writes an `eval_runs` row in both modes; a recorded row has no experiment link. CI runs on a throwaway test database, so CI results stay in the GitHub Actions log.
- **Acceptance:** CI goes red if a trap stops being refused.

### F16. Admin console (P0, 2 h)
- **Pages:**
  - **Users:** list (email, role, status, created, last login, number of transactions; no content); find one user by **exact email** (case ignored); disable / enable.
  - **Default templates:** create, edit, retire. A default's categories can only be added, renamed, reordered and removed (a default has no transactions, so archive and merge don't apply); custom fields follow BR-T11. Retire is **permanent**: its dialog says "This can't be undone. People who already use it keep their copy."
  - **Knowledge library:** upload / replace / delete documents, re-index status. P1; otherwise documents are loaded by the seed script. A guide is a `.md` or `.txt` file, UTF-8, at most **1 MB**, with a title of 1–120 characters. Its slug is made from the title ("Emergency fund basics" → `emergency-fund-basics`); if the slug is taken the upload is refused with "A guide with this title already exists."
  - **Usage:** LLM calls, tokens, estimated cost, refusals, **errors** and **limit reached** per day (totals only; counted from the call status, F18).
  - **Evals:** run history and scores.
  - **Failed jobs:** dead-letter list (job, user ID, reason, time); find a job by **exact user ID or job ID**. A "retry" button is P1.
- **Business rules:** BR-AD1: admin pages never show transaction descriptions, amounts or chat content. BR-AD2: admin actions (disable, template change, document change) are recorded in an `audit_log`. The audit log has **no screen in Phase 1**, on purpose; it is read with SQL when needed. All admin times are UTC (SR3).
- **Acceptance:** a normal user gets 403 on every admin API; disabling a user blocks them within 60 seconds.

### F17. Synthetic data seeder + Load sample data (P0, 1.5 h)
- `seed` command, built in steps as the features it needs arrive: the admin and test users (M1); the 3 default templates and the 3 personas × 6 months of realistic transactions (INR + some USD) with **known true categories** for the categorisation eval (M2); the knowledge documents (M4).
- **"Load sample data" button (P0, because goal G1 depends on it):**
  - It fills the account with the persona that **matches the kind of the user's template** (BR-T1): Salaried → Arjun, Student → Meena, Freelancer → Karthik. It's hidden for kind Custom, which includes a blank template.
  - Persona categories map **by name** onto the user's template (they're the default names). Any unmatched name becomes Uncategorised.
  - Amounts are converted to the user's base currency with the per-date rates (BR-C2).
  - Dates are shifted by whole months so that the last of the 6 months is the user's current month, and rows after today are left out (MM3). Every persona has an income and an expense on the 1st, so even the first day of a month isn't empty. The dashboard and budget alerts therefore always have current data, whenever the button is clicked. Evals keep fixed dates.
  - It's allowed only while the account has no transactions. It runs as one transaction and bumps the data version (MM5).

### F18. Logging, health checks, LLM usage tracking (P0, 2 h)
- Structured JSON logs with a **trace ID** (OpenTelemetry, ADR-0006) that follows a request from the API to the worker through the outbox and Kafka message headers (`traceparent`); traces are viewed in Jaeger. Error responses expose it as `request_id`.
- `/health` (process alive) and `/ready` (Postgres, Redis, Kafka reachable).
- Every LLM call records user ID, purpose (categorise / explain / chat / embed / judge), model, tokens in and out, latency, estimated cost and status in `llm_usage`. The LLM gateway writes it for every purpose (one writer, so nothing is counted twice).

### F19. Tests and CI (P0, 2 h)
- pytest (unit + API tests with a test database), Vitest for key React logic, ruff + type checks.
- GitHub Actions on every push: lint → tests → evals (recorded replies) → build. **CI never calls the real Gemini or the real Frankfurter API**: exchange rates come from a fixed test fixture (an FX fake), so tests never depend on an outside service.

### F20. Forgot / reset password (P1, 0.5 h)
- A reset link with a single-use token valid for 15 minutes. In Phase 1 the "email" is printed to the server log (no email service). The response is always "If that email exists, we've sent a link" (no account discovery). A reset revokes all sessions.
- **Limits** (owner's choice, 2026-12-24): 3 requests per email and 10 per IP each hour, then 429 with a retry time. Requests for unknown emails count in the same way, so the limit doesn't show which emails exist. The new password must pass the common-password check (BR-A1).

---

## 8. User journeys (flows)

| # | Journey | Steps |
|---|---|---|
| J1 | **First visit** | Sign up → auto-login → Onboarding step 1 (currencies) → step 2 (template) → empty dashboard → Add / Import / Load sample data |
| J2 | **Manual entry** | Transactions → "Add" → form (template fields) → save → toast → dashboard and budgets update; alert if a threshold is crossed |
| J3 | **Import** | Import → download sample (optional) → choose file → upload → job card shows queued → processing → result (imported / skipped / errors + report) → review Uncategorised rows in Transactions → fix → "always use" rule |
| J4 | **Budget** | Budgets → set amount per category → save → later, an entry or import crosses 80% → bell shows an alert → click → Budgets page with that category highlighted |
| J5 | **Coach** | Coach → new thread → ask → answer streams with numbers or sources → planner proposes budgets → "Apply?" card → confirm → budgets saved → confirmation in chat |
| J6 | **Export** | Settings or Transactions → Export (all or date range) → job runs → Export history shows "Ready" → download (link valid 15 minutes; can be renewed until the file expires at 24 hours) |
| J7 | **Session** | Access token expires → silent refresh → continue. Refresh fails → login page → after login, back to the page you were on |
| J8 | **Leave** | Settings → Delete account → export prompt → password → confirm → logged out, all data gone |
| J9 | **Admin** | Admin logs in → Admin console (S15 Users, no onboarding, BR-A10) → users / templates / library / usage / evals / failed jobs |
| J10 | **Forgot password (P1)** | Login → "Forgot password" → email → (link in server log) → reset page → new password → login |

## 9. Screens

| # | Screen | Purpose | Main elements and actions | Empty / error states |
|---|---|---|---|---|
| S1 | Sign up | Create account | Email, password (strength hint), submit, link to login | Email taken; weak password; too common password (BR-A1) |
| S2 | Log in | Enter the app | Email, password, "Forgot password" (P1), link to sign up | Wrong credentials (generic); rate-limited (retry time); account disabled (only after the right password, BR-A7) |
| S3 | Forgot / Reset password (P1) | Recover access | Email form; new-password form | Expired / used link; too common password (BR-A1); too many requests (retry time) |
| S4 | Onboarding (2 steps) | First-time setup | Currency pickers; template cards (every default not retired, A to Z, + Blank; F3 step 2) with preview | — |
| S5 | Dashboard | Month at a glance | Month selector, 4 cards (Income, Spend, Saved, Savings rate), category chart, budget bars (from M3), top merchants, recent rows, "Explain my month", currency toggle | Empty month CTA (Add, Import; Sample data only for an account with no transactions, BR-D5); "N pending conversion"; LLM busy |
| S6 | Transactions | Browse and edit | Filters (incl. source with Sample, import and archived categories, BR-L2), search, list with "Load more", add button, **Export** button, row edit, bulk actions, "always use" prompt, pending-conversion badge | No results; no transactions yet CTA |
| S7 | Add / Edit transaction (modal) | One entry | Built-in + custom fields, currency, converted preview, save / delete | Validation errors; duplicate warning; rate pending |
| S8 | Import | Upload and track | Sample CSV download, file picker, rules (size / format / 10 per day), job history (newest first, "Load more", LR1) with status (Queued → Processing → Completed, Completed with errors or Failed) and counts (imported, matched existing, previously deleted, errors), error report link, "re-run categorisation" | Wrong file type / too big; already imported; daily limit reached; job failed (reason) |
| S9 | Budgets | Plan spending | Category list in template order (LR4) with budget input, spend so far, % bar | No expense categories; no budgets yet |
| S10 | Notifications (bell panel) | See alerts | List (newest first, "Load more", LR1), unread badge, mark read / all read, click-through (marks read, opens the alert's month, BR-B6) | No notifications |
| S11 | Coach | Ask the AI | Thread list (latest activity first, "Load more", LR1; new / rename / delete), chat with streaming (20 newest messages, "Load earlier messages", LR2), sources, budget-confirm card, "Remember this?" card, daily-limit counter | Limit reached; coach busy; refusal message |
| S12 | Template editor | Shape your sheet | Categories by group (add / rename / archive / merge / reorder; restore archived, BR-T10), custom fields (add / rename / hide / reorder), dropdown options | Can't delete used category (offer archive / merge) |
| S13 | Exports | Get your data | Request export (all / range), history with status (newest first, "Load more", LR1), download / renew link | Daily limit reached; file expired |
| S14 | Settings | Account | Change password, display currency, time zone (friendly names, e.g. "India (Asia/Kolkata)"), "What the coach remembers" (list, newest first, at most 20 so one page, LR1; delete), export my transactions, delete account | Wrong password; too common new password (BR-A1); nothing remembered yet |
| S15 | Admin: Users | Manage accounts | Table (newest sign-up first, "Load more", LR1), exact-email search, disable / enable; the admin account menu on every admin page has "Change password" (dialog, BR-A10) and Log out | — |
| S16 | Admin: Default templates | Maintain defaults | List (all rows, A to Z by name, LR1), editor (as S12, but categories only add / rename / reorder / remove; F16), retire (permanent) | — |
| S17 | Admin: Knowledge library (P1 UI) | Coach documents | List (all rows, A to Z by title, LR1), upload, replace, delete (each shows its limits, F16), index status | Index failed |
| S18 | Admin: Usage and Evals | Health of AI | Daily usage table and eval run history with scores (each newest first, "Load more", LR1; usage days in UTC, LR2a; usage adds errors and limit reached; failed metrics shown first, BR-V2) | No runs yet |
| S19 | Admin: Failed jobs | Debug pipeline | DLQ list (newest first, "Load more", LR1), search by user ID or job ID, reason, retry (P1) | None |
| S20 | Shared states | — | 404 page, 403 page, global error boundary, session-expired redirect, loading skeletons, toasts; help email on the error and disabled-account pages (SR4) | — |

## 10. Data entities (rough; the detailed schema comes in the architecture design)
User · RefreshToken (family, rotated) · Template (JSONB fields) · Category (group, archived) · Transaction (original + converted money, FX rate and date, status, source, fingerprint, custom-field values JSONB) · UserRule (merchant → category) · MerchantCategoryCache · FxRate (date, base, quote, rate) · ImportJob · ExportJob · Outbox (event, published_at) · DeletedFingerprint · Budget (effective-from month) · Alert · Notification · ChatThread · Agent memory (checkpoints) · UserMemory (notes across chats) · KnowledgeDoc · DocChunk (embedding, tsvector) · MerchantEmbedding · EvalRun · LlmUsage · AuditLog · UserDataVersion.

## 11. Security and privacy requirements
| Area | Requirement |
|---|---|
| Passwords | Argon2; minimum 10 characters; common passwords refused (BR-A1); never logged |
| Tokens | Access 15 min (memory); refresh 7 days (httpOnly, Secure, SameSite=Strict), rotation + reuse detection, Redis blacklist on logout |
| CSRF | The refresh endpoint accepts only same-site cookie requests with a custom header; other endpoints use bearer tokens |
| Authorisation | Role dependency on routes; ownership filter on every query and tool; 404 (not 403) for other users' resources so IDs can't be probed |
| Rate limits (Redis) | Login 5 fails / 15 min per email + IP, and 20 fails / 15 min per IP; sign-up 5 / hour per IP; forgot password 3 / hour per email and 10 / hour per IP (F20); API 120 requests / min per user; coach 30 messages / day; Explain my month 10 / day; imports 10 / day; exports 5 / day; LLM-categorised rows 2,000 / day; plus the global daily LLM cap (MM7) |
| Uploads | Extension + content-type + size checks; parsed as data only; stored privately; pre-signed links only |
| Web headers | CORS allow-list (the frontend's origin only), Content-Security-Policy, X-Content-Type-Options, frame-ancestors none. HSTS on Azure only (Phase 2, section 13) |
| LLM output | Rendered as safe Markdown (no raw HTML, no remote images) |
| AI (OWASP LLM Top 10 2025) | LLM01 injection → BR-SG3; LLM02 sensitive data → BR-SG2; LLM05 output handling → safe rendering; LLM06 excessive agency → BR-M2, BR-G2; LLM08 vector weaknesses → BR-R4; LLM10 unbounded consumption → rate limits + daily coach limit |
| Secrets | `.env` only; `.env.example` committed; never in the frontend |
| Data deletion | Full cascade on delete account (BR-S2); anonymised usage, audit, guardrail-event and dead-letter rows (BR-S3); worker tombstone and DLQ retention of at most 7 days (BR-S4); file clean-up (BR-I12, BR-E3) |
| CSV files | Formula-injection escaping in exports and error reports (BR-E5) |
| Internal services | MCP server with no published port (reachable only by other containers on the Compose network) and a signed 5-minute user context (BR-M2) |
| Audit | Admin actions logged (BR-AD2) |
| Database isolation (Phase 1, ADR-0011) | Postgres **row-level security** on every user-owned table, plus composite `(user_id, …)` foreign keys and least-privilege DB roles (moved into Phase 1 on 2026-12-15 by the database design; see `docs/DB_DESIGN.md`) |

## 12. Non-functional requirements
| Area | Target (local laptop, seeded data) |
|---|---|
| Async | All I/O async; slow work (import, export, embedding, alerts) runs in workers through Kafka |
| Latency | CRUD and list endpoints p95 < 300 ms; dashboard cached p95 < 150 ms; coach first token < 3 s, meaning the first checked sentence (depends on Gemini). Replies that need a question rewrite (BR-R8) or a new chat summary (BR-G8) may take longer |
| Throughput (import) | 1,000 rows < 30 s in fake-LLM mode |
| Page load | Main content visible (LCP) in **2.5 s or less**, the limit web.dev calls good ([LCP](https://web.dev/articles/lcp)). Each page's code loads only when the page is opened. Measured once with Lighthouse on the built app in the M5 review, not in CI (owner's choice, 2026-12-24) |
| Reliability | Transactional outbox, so no event is lost (MM5a); idempotent consumers; 3 retries with jitter then DLQ; a circuit breaker stops calls to Gemini or Frankfurter while they keep failing; LLM failure never blocks non-AI features |
| Scalability readiness | Stateless API (JWT + Redis), so more API copies can be added in Phase 2 behind a load balancer |
| Observability | Trace-ID logs + OpenTelemetry traces (Jaeger), `/health` + `/ready`, LLM usage table |
| Quota safety | `LLM_MODE=fake` for dev / CI; batching; merchant caches; on-demand summaries |
| Accessibility | Labels on all inputs, keyboard navigation, visible focus, colour isn't the only signal |
| Responsive | Desktop first; usable at 375 px width |
| Browsers | Latest Chrome and Edge |

## 13. Phase 2 and out of scope
- **Phase 2:** nginx load balancing (2 API copies) + Locust load test comparing 1 vs 2 copies; Azure + Cloudflare deploy; drag-and-drop template builder; CSV column mapping for other banks; PDF statement parsing; receipt scanning; real email (verification, reset, alert emails); savings-goal calculator; Google sign-in; multiple accounts and balances; recurring-payment detection; refresh of Phase 1 numbers under load.
- **Phase 2 engineering tools (added 2026-12-15, from the architecture gap review), in this order:**
  1. Playwright end-to-end test (journey J1)
  2. Prometheus metrics (p95, consumer lag, outbox backlog)
  3. Sentry error tracking
  4. Testcontainers integration tests
  5. promptfoo red-team run

  The RAG reranker was in this list and moved to Phase 1 on 2026-12-17 (BR-R7). About 11 h was the estimate for all six. See `ARCHITECTURE.md` section 16.
- **Phase 2 scaling plan (added 2026-12-17, details in `ARCHITECTURE.md` section 12.5).** No Phase 1 feature, rule or hour changes:
  1. nginx as load balancer and API gateway in front of 2 API copies, then the Locust test above
  2. Extra import workers, up to 3 import consumers in total (one per Kafka partition)
  3. Azure Static Web Apps as the CDN for the React files only, never for private data
  4. A read-replica test on the laptop, with a version check so BR-D2 still holds
  5. Azure's automatic database backups with point-in-time restore, plus one restore test (no backups in Phase 1: synthetic data, rebuilt by the seeder)

  **Written down but not built:** a sharding plan (`DB_DESIGN.md` section 12) and the CAP choices. **Not used:** microservices (ADR-0001). **Outside the app:** a small consistent-hashing exercise. The hours for this plan are not estimated yet.
- **Phase 2 safety and operations (added 2026-12-24, each decided by the owner; details in `ARCHITECTURE.md` section 12.5).** Hours not estimated yet:
  1. **CAPTCHA:** Cloudflare Turnstile (free plan) on sign-up, and on login after several wrong tries. The exact number is set in Phase 2
  2. **Rollback:** deploy the last good version again (API, worker, MCP and website); the live database is never downgraded; practised once
  3. **Monitoring:** logs and traces in Azure Monitor, plus an email when `/ready` fails
  4. **HSTS** on the API and the website, starting with a short time
- **Never (this project):** real bank connections, investment product suggestions, tax filing, real personal data.

## 14. Success metrics
| Type | Metric | Target |
|---|---|---|
| Product | Time from sign-up to first dashboard insight (with sample data) | < 3 min |
| Product | Categorisation accuracy on seeded data | ≥ 85% |
| AI quality | Eval thresholds (F15) | All pass in CI |
| Safety | Trap refusal, injection resistance, isolation | 100% |
| Engineering | CI green; core flows covered by tests | Every push |
| Learning | Owner can explain every feature in 2 minutes (what, why, how, trade-off) | All 20 features |
| Learning | Owner can make a live change in each hand-written part without AI | 6 of 6 parts + the CRUD + the screen |

## 15. Build plan and learning method

### 15.1 Milestones (in build order)
| Milestone | Features | Hours | Done when |
|---|---|---|---|
| **M1 Foundation** | F1, F2, F18 (seed step 1: admin + test users) | 9 | Log in as a seeded user; `/ready` green; trace IDs in logs and a trace visible in Jaeger |
| **M2 Core money app** | F3, F4, F5 (hand-written CRUD), F6 (hand-written screen), F9, F17 (seed step 2 + sample-data button) + 6 h hand-writing | 21 | Onboard, add entries in two currencies, load sample data, see a cached dashboard |
| **M3 Async pipeline** | F7 (with outbox), F10, F8 | 17 | Import → categorise → alerts fire → export downloads; DLQ demo and crash-recovery (outbox) demo work; budget bars on the dashboard |
| **M4 AI layer** | F11 (+ seed step 3: knowledge documents), F13, F12, F14, F15 | 20.5 | Coach answers with correct numbers and sources, refuses traps, evals pass |
| **M5 Admin and ship** | F16, F19, F20 (P1), buffer | 6 | CI green; admin console works; tag `v1.0` |
| | | **73.5** | |
| | **+ Architecture gap-review items** (added 2026-12-15) | M1 +4.5 (tracing, Docker hardening, JWT keys) · M3 +1.5 (event contracts) · M4 +1.5 (retrieval evals) · M5 +2 (CI security) = **+9.5** | |
| | | **≈ 83** | |
| | **+ Database design items** (added 2026-12-15, ADR-0011/0012) | M1 +5.5 (RLS 3, composite FKs 0.5, DB roles 0.5, schemas per domain 0.5, optimistic locking 1) | |
| | | **≈ 88.5** | |

**Cut order if behind:** (1) P1 items: F20, the knowledge-library upload UI, the DLQ retry button. (2) Merge the budget-alert consumer into the import worker (alerts still work, one consumer less). (3) MCP: keep the tools as plain Python functions called directly by the agents. **Never cut:** auth, ownership checks, Kafka import + outbox + DLQ, cache invalidation, hybrid search, guardrails, evals.

### 15.2 How each feature is learned (no separate learning phase)
1. **Before:** a 5-minute "why this feature, which concept" brief.
2. **Build:** hybrid. Claude writes boilerplate following your pattern; you write the marked core logic with hints, not answers.
3. **After:** a **15–20 minute explanation:** what it does, why this design, how the code flows, where each piece lives, the system-design idea behind it, and 3 likely interview questions.
4. **You write** 3–5 lines in `docs/explain/F<n>.md` in your own words.
5. **You make one small change by hand** (for example, change a limit or add a filter).

**Hand-written by you:** one full CRUD endpoint (F5) and one full React screen (F6), typed line by line, which become the pattern Claude copies; plus the core logic of JWT + refresh (F2), the outbox relay + Kafka consumer + DLQ (F7), Redis cache + invalidation (F9), the hybrid search SQL (F11), the agent router (F12) and one guardrail (F14).

**After the ≈ 88.5 h:** 10 h full review. Then a README (architecture diagram, eval table, decisions) and a demo video.

---

## 16. Gap check

### 16.1 Gaps in the agreed feature list that this PRD fixes
| # | Gap found | Resolution |
|---|---|---|
| 1 | No screen to **set** budgets (only alerts) | F10 Budgets page (S9) + BR-B1 |
| 2 | No first-time flow; the dashboard is empty on day one | F3 onboarding + empty states + sample data |
| 3 | What happens to history when a template changes | BR-T2 to BR-T4 (copy, archive, merge, hide) |
| 4 | Changing base currency would break stored conversions | BR-S1 (locked after the first transaction) |
| 5 | FX rate on weekends / holidays / outages | BR-C2, BR-C4 |
| 6 | Banks use different CSV formats | BR-I1 (one format + sample; mapping is P2) |
| 7 | Refunds and transfers distort totals | BR-I7, BR-D1 |
| 8 | Two identical real rows in one statement would be dropped as duplicates | BR-I4 (occurrence number) |
| 9 | Fixing a category doesn't help next time | BR-L3 user rules, checked first by BR-I6 |
| 10 | Alerts could fire repeatedly | BR-B4 (one per category, month and threshold) |
| 11 | Edits and deletes after an alert | BR-B5 |
| 12 | RAG would be used for totals (wrong tool) | BR-R1 (numbers from SQL tools only) |
| 13 | The AI could change data on its own | BR-G2 + BR-M3 (confirmation) |
| 14 | How the first admin is created; what the admin can see | BR-A9, section 4.2, BR-AD1 |
| 15 | A disabled user's tokens still work | BR-A7 |
| 16 | No forgot-password path | F20 (P1, dev mode) |
| 17 | Deleting an account and its data | BR-S2 |
| 18 | LLM down or over quota | BR-I10, BR-G6, BR-D3, MM7 |
| 19 | The user can't see import progress or failures | BR-I9, BR-I11 |
| 20 | Export links and files living forever | BR-E3 |
| 21 | Copyright of knowledge documents | F11: documents written for this project |
| 22 | Embedding every transaction would burn the quota | BR-R4 (unique merchants only) |
| 23 | Cache serving stale totals after a change | BR-C9 + BR-D2 (data version in the key) |
| 24 | Categories the LLM invents | BR-I6 (must pick from the user's list) |

### 16.2 Missing-screens check (every journey step has a screen)
| Journey | Screens used | Missing? |
|---|---|---|
| J1 First visit | S1 → S4 → S5 | None |
| J2 Manual entry | S6 → S7 → S5 / S10 | None |
| J3 Import | S8 → S6 → S7 | None |
| J4 Budget | S9 → S10 → S9 | None |
| J5 Coach | S11 (confirm card inside) → S9 | None |
| J6 Export | S13 (from S6 / S14) | None |
| J7 Session | S2 + S20 | None |
| J8 Leave | S14 → S2 | None |
| J9 Admin | S15–S19 | None |
| J10 Forgot password | S2 → S3 → S2 | None (P1) |
| Errors | S20 (404, 403, error boundary, session expired) | None |

### 16.3 Independent gap review (2026-12-15) and fixes in v1.1
A separate reviewer read v1 cold and found 3 critical, 15 important and 8 minor issues. The arithmetic (hours, milestones, eval counts) checked out. All of them are fixed in this version:

| Review item | Problem | Fixed by |
|---|---|---|
| C1 | Alert rules contradicted each other (one alert ever vs re-fire) | BR-B4, BR-B5: exactly one per category, month and threshold; no re-fire |
| C2 | Many write paths skipped the data-version bump and change event; event payload undefined | MM5 (every write path listed; payload = affected (category, month) pairs, old + new) |
| C3 | Refund / savings / transfer meaning and dashboard formulas undefined | MM1 (types ↔ groups), MM2 (formulas, Income 0 → "—"), BR-I1, BR-I7 |
| I1 | Date type and time-zone effects | MM3, section 5, BR-S5 |
| I2 | Future-dated entries | MM3: not allowed in Phase 1 |
| I3 | Budget history and old-month alerts | BR-B1 (effective-from), BR-B3, BR-I14 |
| I4 | Manual vs import duplicates, edited or deleted rows, failed-job re-upload, half-done retries | BR-C8, BR-I3, BR-I4, BR-I13 |
| I5 | Merge / archive side effects; merchant cache not per user | BR-T8 to BR-T10, BR-T12, BR-I6 |
| I6 | `rate_pending` behaviour outside the dashboard | MM6, BR-E2, BR-S1, BR-M4 |
| I7 | Sample data persona and mapping; P1 vs goal G1 | F17 (now P0, persona by template) |
| I8 | MCP identity and confirmation token | BR-M2, BR-M3 (internal only, signed 5-minute context, bound single-use token) |
| I9 | No global LLM budget; sign-up unlimited | MM7, BR-A5, section 11 |
| I10 | CSV formula injection | BR-E5 |
| I11 | Delete vs usage / audit rows, in-flight jobs, DLQ | BR-S2 to BR-S4 |
| I12 | Eval recordings after prompt changes; tiny percentages | BR-V1 (recording miss fails CI), thresholds as counts |
| I13 | "Export all my data" promised more than F8 delivers | F3: "Export my transactions"; full export is P2 |
| I14 | How job status reaches the screen; job states | MM8 |
| I15 | Merchant extraction undefined | MM4 |
| M1–M8 (minor) | Part count, untestable FX test, build-order dependencies, missing limits and Export button, wrong BR reference, AED, SSE headers, FX in CI | G4 / section 14, F5 acceptance, 15.1, BR-I2 / S6 / S8, 16.1 #18, BR-C6 (AED removed after a live check), MM8, F19 |

### 16.4 Decisions after the review (2026-12-15, v1.2)
| Decision | Why |
|---|---|
| Budget alerts fire **once per category, month and threshold**; no re-fire (confirmed by the owner) | A simple unique key, and re-firing tells the user nothing new |
| **Transactional outbox added** (MM5a), with a polling relay and no Debezium; +2 h in F7 | Fixes the dual-write gap: a crash between saving and publishing can no longer lose an event. It's also a common Kafka interview question ("what if the service crashes after saving?") |
| Hours are an **estimate, not a locked budget** (owner's choice) | The cut order in 15.1 is still the plan if the work runs late |

## 17. Risks and assumptions
| # | Risk / assumption | Handling |
|---|---|---|
| R1 | **73.5 h is above the 60–65 h first estimate**: the first gap fixes added 8 h, the review fixes 2.5 h and the outbox 2 h. The architecture gap review then added ≈ 9.5 h and the database design ≈ 5.5 h, so ≈ 88.5 h in all. Learning while building usually adds more | Cut order in 15.1; P1 items are first to go |
| R2 | Gemini free-tier limits may be very low (reported cuts in Dec 2025) *(from v2)* | Fake mode, batching, merchant cache, on-demand summaries, daily coach limit; check live limits in AI Studio before M4 |
| R3 | Cloudflare R2 may ask for a payment method before the first bucket (one 2026 guide says so; Cloudflare's page says no card). Not confirmed | `Storage` interface; local folder in development; switch to R2 only if it activates with no charge |
| R4 | Kafka + Docker RAM on the laptop (3 GB Docker limit) *(from v2)* | Native Kafka image; stop it when not needed |
| R5 | Frankfurter is a free community service; it could be slow or down | Rates stored in Postgres; `rate_pending` + retry (BR-C4) |
| R6 | Owner is new to Python and learns at a steady pace | Hand-written CRUD + screen first; explanations after every feature; review hours at the end |
| A1 | Hours include React screens for each feature | Agreed on the call |
| A2 | Phase 1 runs locally in Docker only | Agreed; deploy is Phase 2 |
| A3 | Portfolio and learning MVP with synthetic data, not real users | Based on "phase one is for learning and interviews" |

## 18. Open questions
1. ~~GitHub repo name and visibility~~ Decided 2026-12-15: `money-coach`, public (needed for free code and secret scanning; see `docs/decisions/0009-ci-supply-chain-public-repo.md`).
2. ~~Interview date~~ Decided 2026-12-15: no date yet, so keep the milestone order in 15.1 (M1 → M5). Re-order (RAG, coach and evals earlier) only if a date within about 4 weeks appears.
3. ~~Hours~~ Decided 2026-12-15: about 73.5 h as an estimate, not locked; use the cut order if behind. The total is now ≈ 88.5 h (section 7.1); the v1.4 clarifications and the six additions in v1.5 and v1.6 (BR-R7, BR-R8, BR-R9, BR-G8, BR-G10, BR-G11) have not been estimated yet, nor have the circuit breaker (about 1.5 h) and BR-G12 (about 1 h) added in v1.9.

## 19. Sources
- Anthropic `write-spec` skill (PRD structure): https://raw.githubusercontent.com/anthropics/knowledge-work-plugins/main/product-management/skills/write-spec/SKILL.md
- Frankfurter exchange-rate API (free, no key, INR, historical): https://frankfurter.dev/currencies/inr/ and https://frankfurter.dev/llms.txt
- Cloudflare R2 pricing (10 GB-month free, free egress): https://developers.cloudflare.com/r2/platform/pricing/ ; card question: https://www.cloudflare.com/r2/ and https://tech-insider.org/how-to-set-up-cloudflare-r2-2026/
- OWASP Top 10 for LLM Applications 2025: https://genai.owasp.org/llm-top-10/
- Earlier decisions and sources: `D:\money-coach\docs\PLAN.md` v2 (2026-12-14)
