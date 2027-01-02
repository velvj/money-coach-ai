# Money Coach: Progress Tracker

**Last updated: 2027-01-02** · Tracks [`BUILD_PLAN.md`](BUILD_PLAN.md) v2.1 brick by brick, from scratch to the Azure deploy.
The plan says **what** each brick is and **when it is done**. This file says **where each brick stands**. If they disagree, the plan wins and this file is corrected.

---

## 1. How to read and update this file

### 1.1 Status values
| Status | Meaning | Rule |
|---|---|---|
| ✅ **Completed** | Fully done | The brick's "Done when" in BUILD_PLAN is met **and** its branch is merged into `dev` with green CI (definition of done, BUILD_PLAN 3.2). For bricks with a `[You]` part, that part is done too |
| 🟡 **Partially completed** | Started, something left | Some work is done, but a part, a dependency, a review, the merge or the owner's `[You]` part is still open. The **Notes** column says exactly what is left |
| ⬜ **Yet to start** | Not begun | No work on it yet |
| ⛔ **Blocked** | Cannot move | Something outside the brick stops it. The **Notes** column names the blocker ID from section 4 |

### 1.2 When it is updated
- At the end of **every brick**, in the same feature branch, so the tracker and the code merge together.
- When a blocker appears or is cleared.
- At the end of every milestone: the milestone gate (section 5) and the counts (section 2).
- Every status change needs evidence in the Notes column: a commit, a PR, a CI run, a test result or a date. No status is set from memory.

---

## 2. Dashboard

### 2.1 Overall
| Part | Items | ✅ Completed | 🟡 Partial | ⛔ Blocked | ⬜ Yet to start | Done |
|---|---|---|---|---|---|---|
| **Phase 1: local v1.0** | 40 bricks | 13 | 2 | 0 | 25 | `███░░░░░░░` **32.5 %** |
| **Phase 2: Azure** | 14 steps | 0 | 0 | 0 | 14 | `░░░░░░░░░░` **0 %** |

"Done" counts ✅ only. Partial bricks are not counted until they are complete.

### 2.2 By milestone (Phase 1)
| Milestone | Bricks | ✅ | 🟡 | ⬜ | Base hours (PRD 15.1) | Status | The app can, when done |
|---|---|---|---|---|---|---|---|
| Stage 0: Ground | 0.1–0.7 (7) | 5 | 1 | 1 | ≈ 1.5 (plan) | 🟡 Partially completed | Run on PG 18, live in a public repo with CI |
| **M1: Foundation** | 1.1–1.7 (7) | 7 | 0 | 0 | 19 | ✅ Completed (`v0.1`, 2026-12-28) | Sign up, log in (user and admin), trace in Jaeger; every table exists, isolation proven |
| M2: Core money app | 2.1–2.10 (10) | 1 | 1 | 8 | 21 | 🟡 Started | Onboard, money sheet, two currencies, sample data, cached dashboard + fake AI explanation |
| M3: Async pipeline | 3.1–3.5 (5) | 0 | 0 | 5 | 18.5 | ⬜ Yet to start | Background CSV import, auto-categorise, budget alerts, export; survives crashes and bad messages |
| M4: AI layer | 4.1–4.7 (7) | 0 | 0 | 7 | 22 | ⬜ Yet to start | Coach with correct numbers and cited guides, confirm-click budgets, refuses advice, evals pass |
| M5: Admin, CI, ship | 5.1–5.4 (4) | 0 | 0 | 4 | 8 | ⬜ Yet to start | Admin console, full CI, forgot password, reviewed, demo video, tag `v1.0` |
| **Total** | **40** | **13** | **2** | **25** | **88.5** base · **≈ 115–120** with the plan's extras (BUILD_PLAN 5.5) | | ≈ 7–8 weeks at 4 h/day |

### 2.3 Where we are now
| | |
|---|---|
| **Current brick** | **2.2 F5a CRUD**: built and tested on `feature/2.2-transaction-crud`, waiting for your commit, PR and merge |
| **Branches on GitHub** | `main` = `2775e2e` (PR #20, tag `v0.1`) · `dev` = `b1e6bcc` (PR #29) · every brick branch deleted after merge |
| **Last green CI** | `dev` push 2026-12-28 after PR #29 ([run 52271063727](https://github.com/velvj/money-coach-ai/actions/runs/52271063727)); `main` 2026-12-28 ([run 52262316049](https://github.com/velvj/money-coach-ai/actions/runs/52262316049)) |
| **Open blockers** | 0 blocking a brick · 1 owner action + 9 doc updates open (section 4) |

---

## 3. Next up (the upcoming days)

In build order. Hours are from BUILD_PLAN; "—" means the plan gives no number. Pace: 4 h/day (BUILD_PLAN 5.5).

| # | What | Hours | Needs first |
|---|---|---|---|
| 1 | ~~Finish 1.1: commit → push → PR → CI green → merge~~ ✅ done by you by hand (PR #12, 2026-12-24) | — | — |
| 2 | ~~1.1 `[You]` part: explain one policy and one composite FK~~ ✅ done by you (2026-12-28) | — | — |
| 3 | Stage 0 owner actions: A-04 (section 4) | ≈ 0.5 | — |
| 4 | 0.1: write `docs/explain/F1.md` + one hand change in F1 | — | — |
| 5 | ~~**1.2 Platform core**~~ ✅ merged by you by hand (PR #13, 2026-12-24) | ≈ 2 (*estimate*) | — |
| 6 | ~~**1.3 Tracing + logs**~~ ✅ merged by you by hand (PR #14, 2026-12-24) | 2 | — |
| 7 | ~~**1.4 Auth backend**~~ ✅ your JWT + rotation code, merged by you by hand (PR #15, 2026-12-24) | 4 + JWT keys | — |
| 8 | ~~**1.5 Frontend foundation**~~ ✅ merged by you by hand (PR #16, 2026-12-25) | ≈ 3 (*estimate*) | 1.4 |
| 9 | ~~**1.6 Auth screens**~~ ✅ merged by you by hand (PR #18, 2026-12-25) | — | 1.5 |
| 10 | ~~**1.7 Ops + seed 1**~~ ✅ merged by you by hand (PR #19, 2026-12-28) | — | 1.6 |
| 11 | ~~**M1 release**~~ ✅ done by you by hand: PR #20, tag `v0.1`, sync PR #28 (2026-12-28) | — | 1.7 |
| 12 | ~~**2.1 Seed for the pattern**~~ ✅ merged by you by hand (PR #30, 2026-12-28) | — | M1 |
| 13 | **2.2 F5a CRUD**: 🟡 written by you and tested; commit → PR → merge by you | — | 2.1 |
| 14 | **2.3 F6 list + S6 screen**: the list, bulk edit and rules; then the Transactions screen, written by you | 1.5 + hand-writing | 2.2 |

**M1 left:** nothing.

---

## 4. Blockers and owner actions

| ID | Item | Type | Affects | Who | How to clear | Raised | Status |
|---|---|---|---|---|---|---|---|
| A-01 | Branch protection on `main` and `dev` | Owner action | 0.6 | You | Ruleset `protect-main-and-dev` (id 30406183), **Active** on both: no deletion, no force-push, PR required (0 approvals, conversations resolved, merge + squash), checks `backend` + `frontend` required with the branch up to date. Verified through the GitHub API | 2026-12-23 | ✅ Cleared 2026-12-24 |
| A-02 | The Dependabot fix (`d0fd6a5`: PRs go to `dev`, Python capped at 3.14.x, TypeScript at 6.0.x) is merged into `dev` (PR #17, `a0dc5ab`). Dependabot reads its config from `main` only, so the fix works only after it reaches `main` (at the M1 merge) | Owner action | 0.6 | You | Open PR `feature/0-dependabot` → `dev` on GitHub (the `gh` CLI is not installed); merge when CI is green | 2026-12-23 | ✅ Cleared 2026-12-25; working since the M1 release: 7 update PRs opened against `dev` (#21–#27), none for TypeScript 7 or Python 3.15 |
| A-03 | Dependabot PRs that break ADR-0005 are still open: **#6** TypeScript 7.1.2, **#10** Python 3.15.2-slim. The patch/minor PRs #2–#5 and #7–#9 target `main` | Owner action | 0.6 | You | Close #6 and #10. For #2–#5 and #7–#9, close them and let Dependabot re-open them against `dev` after A-02 reaches `main` | 2026-12-23 | ✅ Cleared 2026-12-25: all 9 closed, 0 PRs open |
| A-04 | Secret push protection and CodeQL default setup. **Both on (2026-12-28):** CodeQL enabled by you; its first scan of `main` succeeded for Python, JavaScript/TypeScript and GitHub Actions ([run 52267316422](https://github.com/velvj/money-coach-ai/actions/runs/52267316422)). Push protection is on, as you saw on the settings page (GitHub shows it only to the owner) | Check | 0.6 | You | Left: look at the scan's results in the Security tab, and the test from 0.6 "Done when": a fake key is blocked on push | 2026-12-24 | 🟡 Partly cleared |
| D-01 | DB_DESIGN §3.2, §4 heading and §11 still say "migration **0001**" creates the tables; after Q6 they are in **0002** | Doc update | 1.1 | Your OK | Edit the 3 lines in DB_DESIGN (v1.14) | 2026-12-24 | ✅ Cleared 2026-12-28 (your OK): §4 heading and §11 corrected, DB_DESIGN v1.14. §3.2 was already right: 0001 creates the schemas |
| D-02 | PRD 15.1 still lists the old M2 order and not the new bricks (1.2, 1.5, 2.7, 2.8, 4.1) and their hours (BUILD_PLAN 11) | Doc update | M2 planning | Your OK | Edit PRD 15.1 | 2026-12-23 | Open |
| D-03 | ARCH 12.5 + ADR-0010 do not yet describe the chosen Azure shape (hybrid, demo-on-demand, registry, OIDC deploy) (BUILD_PLAN 11) | Doc update | P2.0 | Your OK | Edit ARCH 12.5 and ADR-0010 | 2026-12-23 | Open |
| D-04 | Found while building: (1.2) ARCH 3.2 does not list `greenlet` 3.5.6, which SQLAlchemy's async engine needs (added through `sqlalchemy[asyncio]`); ARCH 4 does not list `core/pagination.py`, `core/concurrency.py`, `core/request_id.py`, `events/cloudevents.py` or the `/problems/<name>` problem-type format. (1.3) ARCH 3.2 pins OpenTelemetry 1.46.1 / 0.67b1, now 1.46.2 / 0.67b2 (patch bump, PyPI 2026-12-24); its "async psycopg **Unverified**" note can become verified; FastAPI 0.168 has native tracing, switched off because ADR-0006 chose the contrib instrumentation | Doc update | 1.2, 1.3 | Your OK | Edit ARCH 3.2, 4 and 8 | 2026-12-24 | Open |
| D-05 | Found in 1.4, choices the docs leave open, to write into ARCH 8 and 11: refresh cookie `mc_refresh` (Path `/api/v1/auth`); CSRF header `X-Requested-With: XMLHttpRequest`; problem types `email-taken` (409), `password-too-common` (422), `wrong-password` (422, not 401 so the client doesn't refresh); password max 128 characters; sign-up limit counts every attempt; a successful login clears neither login counter; `typ` is a claim; logout ends the whole session (family) | Doc update | 1.4 | Your OK | Edit ARCH 8 and 11 | 2026-12-24 | Open |
| D-06 | Found in 1.5, to write into ARCH 3.3 and 9: new packages `@fontsource-variable/inter` 5.3.2, `@fontsource-variable/plus-jakarta-sans` 5.3.1, and for tests `jsdom` 31.3.0, `@testing-library/dom` 10.4.2, `@testing-library/user-event` 14.6.15; `uv run task openapi` writes `frontend/openapi.json` and `npm run codegen` builds the client from it (CI fails if either is out of date); refresh and logout are written by hand, not generated; `SUPPORT_EMAIL` in `.env` (SR4). **Design note:** Stitch shows a name ("Arjun") on the account button, but no name is stored anywhere, so it says "Account" / "Admin" with a person icon | Doc update | 1.5 | Your OK | Edit ARCH 3.3 and 9 | 2026-12-25 | Open |
| A-05 | Dependabot PRs #21–#27, taken in together on `feature/0-package-updates`: `fastapi` 0.168.4, `psycopg` 3.3.11, `@reduxjs/toolkit` 2.17.0, `react-redux` 9.3.3, `vite` 8.4.6, `@vitejs/plugin-react` 6.4.0, `msw` 3.0.13. No code change needed; 313 backend + 2 Kafka tests and 117 frontend tests pass, 0 known vulnerabilities, checked live in Docker (2026-12-28) | Owner decision | — | You | Done | 2026-12-28 | ✅ Cleared 2026-12-28: merged by you by hand (PR #29, `b1e6bcc`, CI green); Dependabot closed #21–#27, 0 PRs open |
| D-10 | Found in 2.2: S7 shows the user's custom fields (such as "Payment method"), but no brick names saving their values. Proposal: in 2.6 with the S7 form, once 2.5 has built the field rules | Doc update | 2.6 | Your OK | Add it to BUILD_PLAN 2.6 | 2026-12-28 | Open |
| D-09 | Found in 2.1, choices the docs leave open, to write into PRD MM4 and DB_DESIGN 4.2: the merchant key is the first **two** meaningful words, at most 60 characters (one word would mix BIG BASKET with BIG BAZAAR); words like "dinner" are dropped next to a name, so "Swiggy dinner" = `SWIGGY`, but an unlisted word stays ("Swiggy biryani" = `SWIGGY BIRYANI`); `default_categories` is a list of `{name, grp}` in editor order; a default can't use the names Uncategorised or Transfer; `sort_order` counts from 0 in each group; the seeded test user is Asha | Doc update | 2.1 | Your OK | Edit PRD MM4 and DB_DESIGN 4.2 | 2026-12-28 | Open |
| D-08 | ARCH 3.2 and 3.3 (and the version in ADR-0003) still name the old versions of the A-05 packages | Doc update | A-05 | Your OK | Edit the version numbers | 2026-12-28 | Open |
| D-07 | Found in 1.7, to write into ARCH 4 and 8: `/ready` answers 200 with `checks` and `outbox` (`unpublished`, `oldest_seconds`), or 503 in the normal error format with the same two fields; each check has 2 seconds; a backlog alone never makes it red. The seed asks for one password (the repo is public, so it holds no login) and creates `admin@`, `asha@` and `ravi@example.com` with fixed IDs | Doc update | 1.7 | Your OK | Edit ARCH 4 and 8 | 2026-12-28 | Open |

Nothing above stops the merge of 2.2 or brick 2.3. A-04 must be closed before Stage 0 can be marked completed.

---

## 5. Milestone gates

A milestone is completed only when its gate passes. Then `dev` → PR → `main` and a tag (BUILD_PLAN Q10).

| Milestone | Gate (BUILD_PLAN) | Tag | Status |
|---|---|---|---|
| Stage 0 | PG 18 round-trip; repo with push protection, CodeQL, Dependabot, branch protection; first green CI | — | 🟡 Partially completed: A-04 and 0.1 open |
| M1 | Log in as a seeded user and as admin; `/ready` green; trace in Jaeger; `docker stats` recorded | `v0.1` | ✅ Completed 2026-12-28: all four checks passed (row 1.7), all 7 bricks done, released as `v0.1` (`2775e2e`, PR #20, CI green) |
| M2 | J1 + J2 in under 3 minutes with sample data (G1); `docker stats` recorded | `v0.2` | ⬜ Yet to start |
| M3 | J3, J4, J6 in the browser; crash-recovery and DLQ demos; `docker stats` with Kafka busy | `v0.3` | ⬜ Yet to start |
| M4 | All F15 thresholds pass; CI red when a trap stops being refused; J5 in the browser | `v0.4` | ⬜ Yet to start |
| M5 | Full review, NFRs (LCP ≤ 2.5 s), README, demo video; owner explains every feature in 2 minutes | `v1.0` | ⬜ Yet to start |

---

## 6. Phase 1 bricks

`[You]` = core part you write by hand. Full scope and "Done when" for each brick: BUILD_PLAN 5.

### Stage 0: Ground (≈ 1.5 h)
| Brick | What | Status | Evidence / what is left | Done on |
|---|---|---|---|---|
| 0.1 | `[You]` `docs/explain/F1.md` + one hand change in F1 | ⬜ Yet to start | `docs/explain/` does not exist yet | — |
| 0.2 | PostgreSQL 18 (`pgvector/pgvector:1.0.0-pg18`), migration round-trip | ✅ Completed | PG 18.7, `uuidv7()` works, up/down/up passed; in `749f6e9` | 2026-12-23 |
| 0.3 | Drift fixes: MCP port 8100, `.gitignore` for Terraform, 0001 docstring | ✅ Completed | Stack healthy; in `749f6e9` | 2026-12-23 |
| 0.4 | Doc updates: ADR-0005, ARCH 3.1 + 12.2, DB_DESIGN engine line | ✅ Completed | Owner OK; ARCH v1.13, DB_DESIGN v1.13; in `749f6e9` | 2026-12-23 |
| 0.5 | First commit on `main` | ✅ Completed | `749f6e9` (74 files) | 2026-12-23 |
| 0.6 | Public repo `velvj/money-coach-ai`: push protection, CodeQL, Dependabot, `main` + `dev`, branch protection | 🟡 Partially completed | Done: repo, `main` and `dev` pushed, Dependabot on, branch flow (PR #11), branch protection (A-01), CodeQL and push protection on (A-04). Left: the fake-key test | — |
| 0.7 | Minimal CI: least privilege, SHA-pinned actions, backend + frontend jobs | ✅ Completed | First green run [51337105887](https://github.com/velvj/money-coach-ai/actions/runs/51337105887); `dev` trigger added in PR #11 | 2026-12-23 |

### M1: Foundation (19 h base)
| Brick | What | Hours | Status | Evidence / what is left | Done on |
|---|---|---|---|---|---|
| 1.1 | **Whole schema:** migration 0002, 29 tables, RLS on 18, definer functions, grants, role timeouts, models, DB tests | ≈ 5.5 | ✅ Completed | **Done (2026-12-24):** merged into `dev` by PR #12 (`c5ce39a`), CI green ([PR run 51534864693](https://github.com/velvj/money-coach-ai/actions/runs/51534864693)); 29 tables, 18 with forced RLS, 22 policies, 3 definer functions owned by `mc_definer`; role timeouts in `bootstrap.sql`; 29 models; **120 DB tests pass**, ruff + mypy clean; RLS switched off on one table made the tests fail (they catch leaks). **Your part (2026-12-28):** you explained, after a walkthrough, that a user sees only their own rows and that Postgres saves a transaction only when `user_id` and `category_id` match together | 2026-12-28 |
| 1.2 | Platform core: session sets `app.user_id`, cursor helper, `If-Match`, idempotency, `outbox.write()`, problem types, test fixtures | ≈ 2 *est* | ✅ Completed | Merged into `dev` by PR #13 (`f240d16`), CI green ([PR run 51554535392](https://github.com/velvj/money-coach-ai/actions/runs/51554535392), [dev run 51554722831](https://github.com/velvj/money-coach-ai/actions/runs/51554722831)). `core/db.py` (`user_transaction`, `run_as`: busy DB retried once then 503), `core/pagination.py`, `core/concurrency.py` (`If-Match` 428/412/404), `core/idempotency.py` (Redis `idem:`, 400/422/409), `events/outbox.py` (bump-last enforced), `events/cloudevents.py`, 11 problem types, async test fixtures. 65 new tests, 186 pass; 5 deliberate breaks each made tests fail; a query with no `WHERE` returns only user A's rows. `greenlet` added (D-04 open for the docs) | 2026-12-24 |
| 1.3 | Tracing + logs (F18 part 1): OpenTelemetry → Jaeger, redaction, `request_id` = trace ID | 2 | ✅ Completed | **Merged into `dev` by PR #14 (`695cb2b`), CI green ([PR run 51565463762](https://github.com/velvj/money-coach-ai/actions/runs/51565463762), [dev run 51565644420](https://github.com/velvj/money-coach-ai/actions/runs/51565644420)).** `core/telemetry.py` (OTLP/HTTP → Jaeger; FastAPI, psycopg, redis, httpx; `/health` not traced; every URL query value masked), `core/request_id.py` (`request_id` = trace ID), `core/logging.py` (`trace_id`/`span_id` on every line; password/token/cookie/authorization/secret redacted), 500s now logged with the same `request_id`; worker and mcp set up too. **"Done when" met:** a test shows the log line, the error answer and the span share one trace ID; live, `GET /nope?email=…` answered `request_id` `934d619d…`, the same trace ID in Jaeger, with the URL as `?email=REDACTED`. **28 new tests; 214 pass**, ruff + mypy + pip-audit clean; 5 deliberate breaks each made tests fail. | 2026-12-24 |
| 1.4 | Auth backend (F2): keys, security, **JWT + refresh rotation `[You]`**, deps, rate limits, common-password list, endpoints | 4 + keys | ✅ Completed | **Merged into `dev` by PR #15 (`e4a27c7`), CI green ([PR run 51599431759](https://github.com/velvj/money-coach-ai/actions/runs/51599431759), [dev run 51599655468](https://github.com/velvj/money-coach-ai/actions/runs/51599655468)).** `uv run task keys` (Ed25519 access + mcp-context, never overwritten), `core/security.py` (Argon2 via pwdlib, timing-safe unknown email), `core/deps.py` (`get_current_user` + 60 s Redis active flag → 403 `account-disabled`, `require_user` 409 `onboarding-required`, `require_admin`), `core/ratelimit.py` (5/15 min email+IP, 20/15 min IP, 5/h sign-up), common-password list (Django's, BSD-3, `modules/auth/data/`), `/auth/signup·login·refresh·logout·password`, Compose key mounts (mcp gets only `mcp-context.pub`). **Proof:** with a reference version of your part, all **295 tests passed** (62 new auth tests covering every PRD F2 acceptance line except user A vs B transaction 404, which needs F5a; RLS already proves it at DB level); 7 deliberate breaks, 6 caught, 1 survived because login checks "disabled" twice on purpose; live run in Docker matched. **Your part (hand-written with a guide):** `core/tokens.py` and `modules/auth/rotation.py`; 27 + 7 spec tests pass, full suite **295 passed**, 7 of 7 deliberate breaks caught, live run in Docker matched. **Also fixed:** `.gitignore` `data/` → `/data/` (it hid the password list from Git; a clean copy now passes). | 2026-12-24 |
| 1.5 | Frontend foundation: Stitch pages, 3D pictures, tokens, layouts, S20 states, `formatINR`, codegen, re-auth, lazy routes | ≈ 3 *est* | ✅ Completed | **Merged into `dev` by PR #16 (`73d294e`), CI green ([PR run 51745585717](https://github.com/velvj/money-coach-ai/actions/runs/51745585717), [dev run 51745994195](https://github.com/velvj/money-coach-ai/actions/runs/51745994195)).** Tokens, self-hosted fonts, 24 pictures (512 px WebP, 125 KB in total), user and admin shells with a phone drawer, 404 / 403 / error / session-ended / disabled pages, toasts, skeletons, busy / rate-limit / changed-elsewhere banners, `formatINR` + `formatDate`, `src/api/session.ts` (one refresh per browser: Web Locks + BroadcastChannel), 14 lazy routes with a placeholder until each screen's brick. **"Done when" met:** 404, 403 and error pages compared with their Stitch pages at 1440 and 375 px; **65 Vitest tests pass**, including `formatINR` and re-auth (5 parallel 401s → 1 refresh; 3 tabs never reuse a token). 10 deliberate breaks: 9 caught; the 10th (repeating a request as another user) is protected twice, and removing both protections is caught. Live against Docker: reload → silent sign-in on the same page, nothing in browser storage, log out → old cookie answers 401. Backend: 297 tests pass, ruff + mypy clean; npm audit 0. CI now also runs `npm test` and a codegen check. **Not live-checked:** a real admin login (`create-admin` is 1.7) | 2026-12-25 |
| 1.6 | Auth screens: S1 Sign up, S2 Log in | — | ✅ Completed | **Merged into `dev` by PR #18 (`3ceb4ee`), CI green ([PR run 51756817470](https://github.com/velvj/money-coach-ai/actions/runs/51756817470), [dev run 51756995424](https://github.com/velvj/money-coach-ai/actions/runs/51756995424)).** S1 with strength hint and the "too common" message at the field, S2 with the one generic message, retry times (429), disabled + help line, busy. One guard opens the app after sign-up or login: the page asked for, or Users for an admin (BR-A10). **117 frontend tests** (52 new) and 297 backend tests pass; 13 deliberate breaks all caught (a 14th showed a line that did nothing; removed). **Live in Docker:** sign-up → dashboard, reload → silent refresh, log out, login → back to `/budgets?month=2026-12`, 6th sign-up and 6th wrong login → 429, taken email; both screens checked at 1440 and 375 px. A real admin login and a really disabled account were checked live in 1.7. **Different from Stitch, on purpose:** no "Forgot password?" link until its API exists (5.3); on phones S2 shows the app name once, in the S1 top bar; flat buttons | 2026-12-25 |
| 1.7 | Ops + seed 1: `/ready`, `create-admin`, seed step 1 → **M1 gate** | — | ✅ Completed | **Merged into `dev` by PR #19 (`7ce87ad`), CI green ([PR run 52257574970](https://github.com/velvj/money-coach-ai/actions/runs/52257574970), [dev run 52257765628](https://github.com/velvj/money-coach-ai/actions/runs/52257765628)).** `/ready` (Postgres, Redis, Kafka, outbox backlog), `python -m app.cli create-admin` and `seed` (password typed in, never stored in the repo; a second run changes nothing). **313 backend tests** (16 new) + 2 Kafka tests and 117 frontend tests pass; 13 deliberate breaks all caught. Redis and Kafka now use `127.0.0.1` on the laptop (`localhost` cost about 2 s per connection). **M1 gate checked live in Docker:** login as admin → Users, as Asha → dashboard, each gets 403 in the other area; `/ready` green, red with Kafka stopped, green again after the restart; login trace in Jaeger with the same ID as the log line, no password or email in either. **`docker stats` (idle):** kafka 259 MB, api 112, mcp 84, worker 81, postgres 64, jaeger 35, redis 22 = **about 657 MB** of the 3 GB | 2026-12-28 |

### M2: Core money app (21 h base)
| Brick | What | Hours | Status | Evidence / what is left | Done on |
|---|---|---|---|---|---|
| 2.1 | Seed for the pattern: onboarded test user, default templates, `extract_merchant()`, fingerprint | — | ✅ Completed | Merged into `dev` by you by hand (PR #30, `5db6236`, CI green). `extract_merchant()` (MM4) with 43 sample descriptions; `fingerprint()` (BR-I4: SHA-256, one value pinned so the recipe can't change by accident); template rules in Pydantic (BR-T11, BR-T13); `seed` adds the 3 default templates (fixed IDs, all with "Payment method") and sets up Asha: base INR and a copy of Salaried (18 categories with the 2 system ones); Ravi stays a new user. A second run changes nothing, admin edits included. **433 backend tests** (120 new) + 2 Kafka tests pass, ruff + mypy clean; 14 deliberate breaks: 13 caught, the 14th showed that two date samples were missing (added, now caught). An older RLS test wrongly expected no default templates to exist (fixed). Seed run live in Docker, twice | 2026-12-28 |
| 2.2 | **F5a CRUD `[You]`**: create / edit / delete a transaction, base currency (**the backend pattern**) | part of F5 + hand-writing | 🟡 Partially completed | **Built and tested (2027-01-02), not merged yet. You wrote all 10 functions by hand:** `rules.py` (date, category), `repository.py` (save, read), `service.py` (create, update, delete), `router.py` (3 endpoints). `POST /transactions`, `PATCH` and `DELETE /transactions/{id}` in the base currency: MM1 type ↔ category, no future date in the user's own time zone, `If-Match` (428 / 412), another user's row 404, one outbox event + version bump per write, deleted fingerprints kept (BR-I4 b). Request models, currencies and rounding (`fx/money.py`) and helpers were prepared. **522 backend tests** (89 new) + 2 Kafka and 117 frontend tests pass, ruff + mypy + type check clean; 20 deliberate breaks in the trial solution, all caught. `update_if_version` now refreshes a row the session had already read. Checked live in Docker: 201, 422, 428, 200, 412, 204. Duplicates and other currencies: 2.6 | — |
| 2.3 | F6 list API + **S6 Transactions screen `[You]`** (the frontend pattern) | 1.5 + hand-writing | ⬜ Yet to start | — | — |
| 2.4 | F3 Onboarding + settings, delete account; S4, S14 | 2 | ⬜ Yet to start | From 1.6: send a new account to S4 (until then sign-up opens the dashboard) | — |
| 2.5 | F4 Templates + categories (archive, restore, merge); S12 | 4 | ⬜ Yet to start | — | — |
| 2.6 | F5b FX + duplicates; **circuit breaker `[You]`**; S7 | 3 + 1.5 | ⬜ Yet to start | — | — |
| 2.7 | Redis-down rules | — | ⬜ Yet to start | — | — |
| 2.8 | LLM gateway, fake mode | ≈ 2 *est* | ⬜ Yet to start | — | — |
| 2.9 | F9 Dashboard + Explain; **cache + invalidation `[You]`**; S5 | 3 | ⬜ Yet to start | — | — |
| 2.10 | F17 Sample data → **M2 gate** | 1.5 | ⬜ Yet to start | — | — |

### M3: Async pipeline (18.5 h base)
| Brick | What | Hours | Status | Evidence / what is left | Done on |
|---|---|---|---|---|---|
| 3.1 | Storage: R2 spike, local + R2 backends | 0.5 spike | ⬜ Yet to start | Pre-check: R2 without a card | — |
| 3.2 | Event platform: Kafka, CloudEvents, contracts; **outbox relay, consumer base, DLQ `[You]`**; schedulers | 1.5 + part of F7 | ⬜ Yet to start | — | — |
| 3.3 | F7 CSV import + categoriser; S8 | 11 total with 3.2 | ⬜ Yet to start | Pre-check: long import vs `max_poll_interval_ms` | — |
| 3.4 | F10 Budgets + alerts + notifications; S9, S10, S5 bars | 4 | ⬜ Yet to start | — | — |
| 3.5 | F8 Export; S13 → **M3 gate** | 2 | ⬜ Yet to start | — | — |

### M4: AI layer (22 h base)
| Brick | What | Hours | Status | Evidence / what is left | Done on |
|---|---|---|---|---|---|
| 4.1 | Live + recorded LLM modes; **read live Gemini limits `[You]`** | ≈ 1.5 *est* | ⬜ Yet to start | Pre-check: live Gemini limits | — |
| 4.2 | F11 RAG: ingest, embeddings, reranker; **hybrid search SQL `[You]`** | 6 | ⬜ Yet to start | Pre-check: embedding model, reranker RAM | — |
| 4.3 | F13 MCP server: 8 tools, user-context JWT, confirm token | 3.5 | ⬜ Yet to start | Pre-check: `langchain[mcp]` contents | — |
| 4.4 | F12 Coach core: checkpoints, threads, SSE; **router `[You]`**; S11 | part of 5 | ⬜ Yet to start | — | — |
| 4.5 | F12 Coach complete: confirm card, memories, routing, semantic cache, feedback | rest of 5 + 1 | ⬜ Yet to start | — | — |
| 4.6 | F14 Guardrails; **one guardrail `[You]`** | 3 | ⬜ Yet to start | — | — |
| 4.7 | F15 Evals; **design 5 golden questions `[You]`** → **M4 gate** | 3 + 1.5 | ⬜ Yet to start | — | — |

### M5: Admin, CI, ship (8 h base)
| Brick | What | Hours | Status | Evidence / what is left | Done on |
|---|---|---|---|---|---|
| 5.1 | F16 Admin console; S15–S19 | 2 | ⬜ Yet to start | — | — |
| 5.2 | F19 Full CI: integration job, evals, Trivy, audits | 2 + 2 | ⬜ Yet to start | — | — |
| 5.3 | F20 Forgot / reset password; S3 (first to cut if behind) | 0.5 | ⬜ Yet to start | From 1.6: add the "Forgot password?" link to S2 | — |
| 5.4 | Ship: review, NFRs, accessibility, README, demo video, tag `v1.0` → **M5 gate** | 10 + ≈ 4 | ⬜ Yet to start | — | — |

---

## 7. Features (PRD F1–F20)

A feature is completed when all its bricks are, **and** its `docs/explain/F<n>.md` + one hand change are done (learning loop, BUILD_PLAN 3.2).

| F | Feature | Bricks | Status | explain note |
|---|---|---|---|---|
| F1 | Project setup and skeleton | Stage 0 | 🟡 Partially completed (code done; explain note open) | ⬜ |
| F2 | Sign up, login, roles, account security | 1.4, 1.6 | 🟡 Partially completed (backend and screens done; `create-admin` done in 1.7; explain note open) | ⬜ |
| F3 | Onboarding and settings | 2.4 | ⬜ Yet to start | ⬜ |
| F4 | Personal-finance templates | 2.5 | ⬜ Yet to start | ⬜ |
| F5 | Manual entry with currency conversion | 2.2, 2.6 | 🟡 Partially completed (2.2 built, not merged) | ⬜ |
| F6 | Transactions list | 2.3 | ⬜ Yet to start | ⬜ |
| F7 | CSV import pipeline | 3.2, 3.3 | ⬜ Yet to start | ⬜ |
| F8 | Bulk export | 3.5 | ⬜ Yet to start | ⬜ |
| F9 | Dashboard + "Explain my month" | 2.8, 2.9 | ⬜ Yet to start | ⬜ |
| F10 | Budgets, alerts, notifications | 3.4 | ⬜ Yet to start | ⬜ |
| F11 | RAG with hybrid search | 4.2 | ⬜ Yet to start | ⬜ |
| F12 | Multi-agent coach chat with streaming | 4.4, 4.5 | ⬜ Yet to start | ⬜ |
| F13 | MCP server | 4.3 | ⬜ Yet to start | ⬜ |
| F14 | AI guardrails | 4.6 | ⬜ Yet to start | ⬜ |
| F15 | Evals | 4.1, 4.7 | ⬜ Yet to start | ⬜ |
| F16 | Admin console | 5.1 | ⬜ Yet to start | ⬜ |
| F17 | Synthetic data + "Load sample data" | 1.7, 2.1, 2.10 | 🟡 Partially completed (step 1: admin and test users; step 2a, templates and Asha, in 2.1) | ⬜ |
| F18 | Logging, health checks, LLM usage | 1.3, 1.7, 2.8 | 🟡 Partially completed (logs, traces, `/ready`; LLM usage comes in 2.8) | ⬜ |
| F19 | Tests and CI | 0.7, 5.2 | 🟡 Partially completed (minimal CI done in 0.7) | ⬜ |
| F20 | Forgot / reset password (P1) | 5.3 | ⬜ Yet to start | ⬜ |

The database for every feature already exists after Brick 1.1, but a feature's status moves only when its own bricks do.

---

## 8. Screens (Stitch → React, BUILD_PLAN 7)

| Screen | Brick | Status | Screen | Brick | Status |
|---|---|---|---|---|---|
| S1 Sign up | 1.6 | ✅ | S11 Coach | 4.4, 4.5 | ⬜ |
| S2 Log in | 1.6 | ✅ | S12 Template editor | 2.5 | ⬜ |
| S3 Forgot / Reset | 5.3 | ⬜ | S13 Exports | 3.5 | ⬜ |
| S4 Onboarding | 2.4 | ⬜ | S14 Settings | 2.4 (+3.5, 4.5) | ⬜ |
| S5 Dashboard | 2.9 (+2.10, 3.4) | ⬜ | S15 Admin users | 5.1 | ⬜ |
| S6 Transactions `[You]` | 2.3 | ⬜ | S16 Admin templates | 5.1 | ⬜ |
| S7 Add / Edit | 2.6 | ⬜ | S17 Knowledge library | 5.1 | ⬜ |
| S8 Import | 3.3 | ⬜ | S18 Usage + evals | 5.1 | ⬜ |
| S9 Budgets | 3.4 | ⬜ | S19 Failed jobs | 5.1 | ⬜ |
| S10 Notifications | 3.4 | ⬜ | S20 Shared states | 1.5 | ✅ |

Design: all 25 approved Stitch pages exist (checked 2026-12-23). A screen is ✅ when it matches its Stitch page at 1440 and 375 px with empty, loading and error states, and its BUILD_PLAN 7.2 fix is applied.

---

## 9. Checks before a brick (BUILD_PLAN 8)

| Before | Check | Status | Result |
|---|---|---|---|
| 1.1 | Whole DDL on PG 18 (the SQL had never run) | ✅ Completed | Ran as written, no DDL change needed (2026-12-24). One model fix: the generated search columns can be NULL |
| 1.3 | Async psycopg spans | ✅ Completed | Works: SQLAlchemy's async psycopg connections are traced, in the request's trace, with SQL text but no parameter values (`tests/db/test_tracing_db.py`, 2026-12-24). No manual spans needed |
| 1.4 | Licence and source of the common-password list | ✅ Completed | SecLists data has no stated licence; NCSC file is gone (404). Chosen by you: **Django's `common-passwords.txt.gz`** (19,640 entries, BSD-3, from HIBP Pwned Passwords v6), kept unchanged with Django's licence and a README (SHA-256 recorded) |
| 3.1 | R2 without a card; aioboto3 `endpoint_url` | ⬜ Yet to start | — |
| 3.3 | Long import vs `max_poll_interval_ms` | ⬜ Yet to start | — |
| 4.1 | Live Gemini limits per model | ⬜ Yet to start | — |
| 4.2 | Embedding model in LangChain; reranker RAM/speed; Redis vector-set expiry | ⬜ Yet to start | — |
| 4.3–4.5 | `langchain[mcp]` contents; nested traces; repeated feedback | ⬜ Yet to start | — |
| every milestone | Re-read version pins from PyPI / npm / Docker Hub / nodejs.org; OSV | 🟡 M1 checked; repeats each milestone | 2026-12-28: `pip-audit` and `npm audit` find 0 known vulnerabilities. Newer versions exist, none is a security fix we need: Python `fastapi`, `psycopg`, `uvicorn`, `mypy`, `ruff`; npm `@reduxjs/toolkit`, `@vitejs/plugin-react`, `msw`, `react-redux`, `react-router`, `vite`, both `@fontsource-variable` fonts (new major). `typescript` stays on 6.0.x (ADR-0005). Dependabot has opened PRs #21–#27 (A-05) |

---

## 10. Phase 2: Azure deploy (≈ 17.5 h *estimate*, BUILD_PLAN 9)

Starts after `v1.0`. P2.0 must pass before any Terraform.

| Step | What | Hours | Status | Notes |
|---|---|---|---|---|
| P2.0 | Spike: open facts (BYPASSRLS on Azure, pgvector, environment charge, registry, Bastion) | 2 | ⬜ Yet to start | Needs D-03 |
| P2.1 | Terraform base | 2 | ⬜ Yet to start | — |
| P2.2 | Network: VNet, subnets, NSG | 1.5 | ⬜ Yet to start | — |
| P2.3 | PostgreSQL Flexible 18 + migrations job | 2 | ⬜ Yet to start | — |
| P2.4 | Kafka + Redis VM | 1.5 | ⬜ Yet to start | — |
| P2.5 | Images: build, Trivy, push by digest | 1 | ⬜ Yet to start | — |
| P2.6 | Container Apps: api, mcp, worker | 2.5 | ⬜ Yet to start | — |
| P2.6a | Monitoring: Application Insights + `/ready` alert | not estimated | ⬜ Yet to start | — |
| P2.7 | Frontend (Static Web Apps) + domain, CORS, CSP | 1.5 | ⬜ Yet to start | — |
| P2.7a | Turnstile + HSTS | not estimated | ⬜ Yet to start | — |
| P2.8 | Storage (R2 or fallback) | 0.5 | ⬜ Yet to start | — |
| P2.9 | CD with OIDC: deploy, destroy, rollback practised | 1.5 | ⬜ Yet to start | — |
| P2.10 | Smoke + seed: J1–J9 by hand, one live eval | 1 | ⬜ Yet to start | — |
| P2.11 | Teardown: ₹0 running cost | 0.5 | ⬜ Yet to start | — |

Phase 2 extras (BUILD_PLAN 10: Playwright, Prometheus, Sentry, Testcontainers, promptfoo, backup test, scaling tests) are tracked here once Phase 2 starts.

---

## 11. Change log
| Date | Change |
|---|---|
| 2027-01-02 | Brick 2.2 built and tested locally, all 10 functions written by you; 🟡 until merged |
| 2026-12-28 | Brick 2.2 started on `feature/2.2-transaction-crud`: tests and empty functions ready for you. D-10 added |
| 2026-12-28 | Brick 2.1 merged into `dev` by you by hand (PR #30, `5db6236`, CI green) → ✅. Phase 1 now 13 ✅ (32.5 %); M2 1 of 10 |
| 2026-12-28 | Brick 2.1 built and tested locally; 🟡 until merged. D-09 added |
| 2026-12-28 | Package updates merged into `dev` by you by hand (PR #29, `b1e6bcc`, CI green); A-05 cleared |
| 2026-12-28 | 7 package updates built and tested on one branch (A-05); 🟡 until merged. D-08 added |
| 2026-12-28 | CodeQL and push protection turned on by you; the first CodeQL scan succeeded. A-04 has only the results check and the fake-key test left |
| 2026-12-28 | **M1 released by you by hand:** PR #20 `dev` → `main` (`2775e2e`, CI green), tag `v0.1`, then PR #28 `main` → `dev` (`dabcb5c`). A-05 added for the 7 update PRs |
| 2026-12-28 | Brick 1.1 → ✅: you explained the two database rules. Phase 1 now 12 ✅ (30 %); all 7 M1 bricks done, the release is left |
| 2026-12-28 | Brick 1.7 merged into `dev` by you by hand (PR #19, `7ce87ad`, CI green) → ✅. Phase 1 now 11 ✅ (27.5 %); M1 6 of 7. Milestone version and vulnerability check done |
| 2026-12-28 | Brick 1.7 built and tested locally (16 new tests, 313 backend tests pass); all four M1 gate checks passed live; 🟡 until merged. D-07 added |
| 2026-12-28 | D-01 cleared: migration numbers corrected in DB_DESIGN (v1.14). 1.1 now waits only for your explanation |
| 2026-12-25 | Brick 1.6 merged into `dev` by you by hand (PR #18, `3ceb4ee`, CI green) → ✅. Phase 1 now 10 ✅ (25 %); M1 5 of 7 |
| 2026-12-25 | Brick 1.6 built and tested locally (52 new tests, 117 frontend tests pass; sign-up, login and limits checked live in Docker); 🟡 until merged. Notes added to 2.4 and 5.3 |
| 2026-12-25 | Commit messages tidied, so every commit ID changed (files, authors and dates are the same). The IDs in this file are the new ones; the older CI runs show the old ones |
| 2026-12-25 | Brick 1.5 merged into `dev` by you by hand (PR #16, `73d294e`, CI green) → ✅. Phase 1 now 9 ✅ (22.5 %); M1 4 of 7. Plan, PRD and tracker tables simplified in the same PR |
| 2026-12-25 | Brick 1.5 built and tested locally (65 frontend tests, live refresh and log out in Docker); 🟡 until merged. D-06 added |
| 2026-12-24 | Brick 1.4 merged into `dev` by you by hand (PR #15, `e4a27c7`, CI green) → ✅. Phase 1 now 8 ✅ (20 %); M1 3 of 7 |
| 2026-12-24 | Brick 1.4: owner's JWT and refresh-rotation code written and verified (295 tests); `.gitignore` fixed so the password list is committed; ready for the PR |
| 2026-12-24 | Brick 1.4 started: pre-check ✅ (Django's password list, your choice); first parts built and tested; the hand-written JWT + rotation part is next. D-05 added |
| 2026-12-24 | Brick 1.3 merged into `dev` by you by hand (PR #14, `695cb2b`, CI green) → ✅. Phase 1 now 7 ✅ (17.5 %); M1 2 of 7 |
| 2026-12-24 | Brick 1.3 built and tested locally (28 new tests, 214 pass; live trace in Jaeger matches `request_id`); 🟡 until merged. Pre-check "async psycopg spans" ✅. D-04 extended |
| 2026-12-24 | Brick 1.2 merged into `dev` by you by hand (PR #13, `f240d16`, CI green) → ✅. Phase 1 now 6 ✅ (15 %) |
| 2026-12-24 | Brick 1.2 built and tested locally (65 new tests, 186 pass); 🟡 until merged. New doc item D-04 (greenlet + new core files) |
| 2026-12-24 | Brick 1.1 merged into `dev` (PR #12, `c5ce39a`, CI green); stays 🟡 until your explanation and D-01 are done |
| 2026-12-24 | A-01 cleared: ruleset `protect-main-and-dev` active on `main` and `dev` (checked through the GitHub API) |
| 2026-12-24 | Tracker created from BUILD_PLAN v2.1, with status checked against the repo, GitHub (branches, PRs, CI runs) and the local database. Brick 1.1 built and tested locally, not yet merged |
