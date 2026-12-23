# ADR-0011: Database-level user isolation: composite foreign keys, row-level security in Phase 1, least-privilege roles

- Status: Accepted (2026-12-15). D9 (the privileged roles `mc_owner` BYPASSRLS, `mc_jobs`, `mc_definer`) confirmed by the owner on 2026-12-15. Revised 2026-12-15 after the independent database review
- Date: 2026-12-15
- Deciders: project owner

## Context and problem statement
Money Coach is multi-user, and every query must be filtered by the logged-in user (PRD §5, goal G5: zero cross-user leaks). The final architecture relied on app-level `WHERE user_id = …` filters and put Postgres row-level security (RLS) in Phase 2. The verified Supabase skill `supabase-postgres-best-practices` rates RLS **CRITICAL** for multi-tenant data ("enforce isolation in the database, not only app WHERE clauses") and least privilege as a core rule.

## Decision drivers
- A single missed filter must not leak data (fail closed)
- Interview value: isolation enforced at several layers
- Small cost within the plan (≈ 88.5 h with ADR-0012)

## Options considered

### Option A: App filters only (previous plan)
| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost (₹ / hours / RAM) | ₹0 / 0 h / none |
| Scalability | Fine |
| Team familiarity | High |
| Interview value | Low |
- Good, because it is simple.
- Bad, because one missed `WHERE` leaks data, and nothing in the database stops cross-user links.

### Option B: Composite FKs + RLS + least-privilege roles
| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost (₹ / hours / RAM) | ₹0 / ~4.5 h (FKs 0.5, RLS 3, roles 0.5, plus definer functions) / none |
| Scalability | RLS cost kept low with `(SELECT fn())` and indexed `user_id` (Supabase `security-rls-performance`) |
| Team familiarity | New |
| Interview value | High |
- Good, because it gives three layers: app filters, schema constraints and RLS, and fails closed.
- Bad, because every transaction must set `app.user_id`, and cross-user jobs need a special role.

## Trade-off analysis
Option B adds about 4.5 hours and some setup rules, in exchange for defence in depth that a reviewer can see in the schema itself.

## Decision
- **D1:** every user-owned parent has `UNIQUE (user_id, id)`, and children use composite foreign keys `(user_id, …)`.
- **D2:** `ENABLE` + `FORCE ROW LEVEL SECURITY` on every user-owned table.
  - The policies are `user_id = (SELECT app.current_user_id())`.
  - Each request, event or tool call sets `set_config('app.user_id', …, true)` (transaction-local, safe with pools).
  - Admins get no access to money rows.
- **D3:** roles `mc_owner` (migrations), `mc_app` (api, worker consumers, outbox relay), `mc_mcp` (tool server: read + budgets, column-limited on `auth.users`), `mc_readonly` (debugging; named in the policies). The app never connects as the owner.
- **Bootstrap:** pgvector is not a trusted extension and only a superuser can create `BYPASSRLS` roles, so `db/bootstrap.sql` creates the roles, database and extension once as the superuser; Alembic does the rest.
- **D9 (confirmed 2026-12-15):**
  - `mc_owner` has `BYPASSRLS`, so data migrations and backfills are not silently filtered to 0 rows by `FORCE`d RLS. It is never used at runtime.
  - `mc_jobs` (`BYPASSRLS`, narrow column-level grants) only for cross-user schedulers.
  - `mc_definer` (`NOLOGIN`, `BYPASSRLS`, `SELECT` on 3 tables) owns the login/refresh/admin `SECURITY DEFINER` functions, so they never run with DDL rights.

Full SQL: `docs/DB_DESIGN.md` sections 3–6.

## Consequences
- Easier: isolation bugs fail closed; the security story is visible in the schema.
- Harder: every DB transaction starts with `set_config`; tests must cover the policies; jobs and definer functions need care.
- Neutral: the PRD security table moves RLS from Phase 2 to Phase 1; the plan grows to ≈ 88.5 h with ADR-0012.
- Revisit when: an external identity provider is adopted (map its subject to `app.user_id`).

## Confirmation
DB tests (DB_DESIGN §13):
- user A with no `WHERE` sees 0 of user B's rows
- unset `app.user_id` sees 0 rows
- a cross-user foreign key is rejected
- role grants behave as listed

## Action items
- [ ] `db/bootstrap.sql` creates the roles, database and pgvector (superuser, once)
- [ ] Migration 0001 creates schemas, grants, tables, policies and functions
- [ ] CI catalog check: every user-owned table has ENABLE + FORCE row security
- [ ] Repository base class sets `app.user_id` / `app.role` at the start of each transaction
- [x] Owner confirms D9 (2026-12-15)
