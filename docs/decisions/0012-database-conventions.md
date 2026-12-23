# ADR-0012: Database conventions: schemas per domain, text + CHECK lists, no partitioning yet, rounding, optimistic locking

- Status: Accepted (2026-12-15)
- Date: 2026-12-15
- Deciders: project owner

## Context and problem statement
The physical database design (`docs/DB_DESIGN.md`) needed five cross-cutting conventions that the architecture had not fixed. Each was decided one at a time with a recommended answer, checked against the Supabase `supabase-postgres-best-practices` skill and PostgreSQL / Python / RFC documentation.

## Decision drivers
- Industry-standard, evidence-backed choices
- Easy to change while learning (Alembic migrations)
- Correct money arithmetic
- No lost updates

## Options considered

### Option A: Defaults
`public` schema only, Postgres `ENUM` types, partition from day 1, round wherever convenient, last write wins.
| Dimension | Assessment |
|---|---|
| Complexity | Mixed: partitioning and enums add migration pain |
| Cost (₹ / hours / RAM) | ₹0 / similar / none |
| Scalability | Partitioning early is premature |
| Team familiarity | Medium |
| Interview value | Low–medium |
- Good, because there is less to decide.
- Bad, because enum values can't be dropped, rounding differs between Python and SQL, and two tabs silently overwrite each other.

### Option B: The chosen conventions
| Dimension | Assessment |
|---|---|
| Complexity | Low–medium |
| Cost (₹ / hours / RAM) | ₹0 / ~1.5 h (schemas 0.5, optimistic locking 1) / none |
| Scalability | A partition path is documented; schemas let a domain move out as a block |
| Team familiarity | New, small |
| Interview value | High |
- Good, because each choice cites a source and avoids a known trap.
- Bad, because Alembic needs multi-schema setup, and PATCH/DELETE need `If-Match`.

## Trade-off analysis
Option B costs about 1.5 hours and removes four real failure modes: enum lock-in, rounding mismatch, lost updates and unclear module ownership.

## Decision
- **D4:** fixed lists are `text` + a named `CHECK`, mirrored by Python `StrEnum`. PostgreSQL has no command to drop an enum value ([ALTER TYPE](https://www.postgresql.org/docs/current/sql-altertype.html)); the Supabase skill allows text + CHECK.
- **D5:** schemas `auth`, `money`, `ai`, `ops`, plus `app`, `auth_api`, `admin_api` and `ext` (extensions). Grants are per schema.
- **D6:** no partitioning in Phase 1. Monthly `RANGE (txn_date)` partitions come when rows near ~100M (Supabase `schema-partitioning`), with `PRIMARY KEY (id, txn_date)` as PostgreSQL requires. No table has a foreign key to `money.transactions`, so the move stays cheap.
- **D7:** money is converted once, in Python, with `ROUND_HALF_UP`, and stored. Python's `Decimal` defaults to half-even and PostgreSQL's `round(numeric)` rounds ties away from zero, so a single rule in a single place avoids mismatches. Amounts are validated against ISO 4217 minor units (JPY 0).
- **D8:** `row_version` on editable tables. Every editable row carries `row_version` in its JSON (and `GET /me` and `GET /template` return it as an `ETag`); edits require `If-Match`; a mismatch returns **412** (RFC 9110), a missing header **428** (RFC 6585). Exceptions and the full contract: ARCHITECTURE §8. The update is a conditional `UPDATE … WHERE row_version = :v RETURNING`; 0 rows means the version changed **or** the row isn't the user's, so the ID is then looked up under RLS: no row → **404**, a row → **412** (clarified 2026-12-16).
- **Keys** (from the skill): time-ordered `uuidv7()` for exposed IDs; `bigint` identity for internal append-only logs.

## Consequences
- Easier: list changes are one migration; money totals are exact and reproducible; two-tab edits are detected.
- Harder: Alembic multi-schema configuration; the frontend sends `If-Match`.
- Neutral: about +1.5 h (part of the ≈ +5.5 h total with ADR-0011).
- Revisit when: `money.transactions` approaches ~100M rows (partition), or a list needs labels or ordering (move it to a lookup table).

## Confirmation
DB tests (DB_DESIGN §13): `CHECK` rejections, rounding table tests (ties, JPY), and an optimistic-lock conflict → 412, with another user's or a deleted ID → 404.

## Action items
- [ ] SQLAlchemy `naming_convention` + `include_schemas=True`
- [ ] `fx.to_base()` with `ROUND_HALF_UP` and tests
- [ ] Repository helper for conditional updates + `If-Match` handling
