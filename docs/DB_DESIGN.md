# Money Coach: Database Design (PostgreSQL)

**Phase 1 · v1.13 · 2026-12-23** · Physical design for [`PRD.md`](PRD.md) v1.13 and [`ARCHITECTURE.md`](ARCHITECTURE.md) v1.12. Decisions in [ADR-0011](decisions/0011-database-isolation-rls-roles.md) and [ADR-0012](decisions/0012-database-conventions.md). v1.1 and v1.2 apply two independent database reviews; v1.3 applies the confirmed items of the pre-build gap review in `GAPS.md` (section 17).

| | |
|---|---|
| Status | v1.12 (notes for the owner's 2026-12-23 doc decisions, no schema change, section 17). v1.11 added UX review fixes: a guide-title check and notes. v1.10 added list paging indexes for PRD LR1–LR4. All fixes from three independent reviews and the confirmed `GAPS.md` items applied; design choices A–E decided by the owner (section 18). **Not yet executed against a real database** (section 13) |
| Engine | PostgreSQL **18.7** + pgvector **1.0.0** (`pgvector/pgvector:1.0.0-pg18`), ADR-0005 amended 2026-12-23 (was 19.0; Azure Flexible Server documents 18) |
| Skills applied | **Timescale/TigerData's official `design-postgres-tables`** (Apache-2.0; installed locally with 5 doc-verified corrections; compliance check in section 15); Supabase's official **`supabase-postgres-best-practices`** v1.1.1 (26 rules); Anthropic's `system-design` and `sql-queries`. No Anthropic skill is dedicated to database design |
| Evidence rule | Every rule cites the PRD/architecture requirement it serves or the skill rule / PostgreSQL doc it follows. Anything unverified is marked **Unverified** |

---

## 1. Decisions
| # | Decision | Source of the rule |
|---|---|---|
| D1 | **Composite tenant foreign keys**: every user-owned parent has `UNIQUE (user_id, id)`; children reference `(user_id, …)` | PRD §5, G5; PostgreSQL multi-column FKs |
| D2 | **Row-level security in Phase 1** on every user-owned table | Supabase `security-rls-basics` (CRITICAL), `security-rls-performance` |
| D3 | **Least-privilege roles**; never the DDL owner at runtime | Supabase `security-privileges` |
| D4 | Fixed lists as **`text` + named `CHECK`**, mirrored by Python `StrEnum` | design-postgres-tables (enums for small stable sets only; evolving values → text + CHECK); [ALTER TYPE](https://www.postgresql.org/docs/current/sql-altertype.html) has no drop-value command |
| D5 | **One schema per domain**: `auth`, `money`, `ai`, `ops` + `app`, `auth_api`, `admin_api`, `ext` | ADR-0001; [PostgreSQL schemas](https://www.postgresql.org/docs/current/ddl-schemas.html) |
| D6 | **No partitioning in Phase 1**; documented path | design-postgres-tables / Supabase (>100M rows); [partitioning](https://www.postgresql.org/docs/current/ddl-partitioning.html) |
| D7 | **Money rounded once, in Python, `ROUND_HALF_UP` to the currency's minor units**, and stored | [Python decimal](https://docs.python.org/3/library/decimal.html); [PostgreSQL round(numeric)](https://www.postgresql.org/docs/current/functions-math.html) |
| D8 | **Optimistic locking**: `row_version` + `If-Match` → 412 when the row changed, 404 when it isn't the user's or no longer exists (section 8) | RFC 9110 §13.1.1, §15.5.13 |
| D9 | **Privileged roles** (owner chose A = three roles, 2026-12-15): `mc_owner` with `BYPASSRLS` (migrations and backfills only), `mc_jobs` (cross-user schedulers), `mc_definer` (owns the `SECURITY DEFINER` functions) | Follows from D2 + D3; PostgreSQL [CREATE ROLE](https://www.postgresql.org/docs/current/sql-createrole.html), [row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) |

---

## 2. Conventions
| Topic | Rule | Why |
|---|---|---|
| Names | Unquoted lowercase `snake_case`; plural tables; `<table>_<cols>_<key|fkey|chk|idx>` | design-postgres-tables (identifiers); SQLAlchemy `naming_convention` gives the same names |
| Exposed keys | `uuid PRIMARY KEY DEFAULT uuidv7()` | design-postgres-tables: UUID "for opaque IDs", `uuidv7()` preferred on PG18+ |
| Internal append-only logs | `bigint GENERATED ALWAYS AS IDENTITY` | design-postgres-tables / Supabase `schema-primary-keys` |
| Text | `text` + `CHECK (length(…) …)`; never `varchar(n)` / `char(n)` | design-postgres-tables (types to avoid) |
| Currency codes | `text CHECK (col ~ '^[A-Z]{3}$')`; allowed set in `SUPPORTED_CURRENCIES` (BR-C6) | ISO 4217 |
| Money | `numeric(14,2)`; FX rate `numeric(18,8)`; always `> 0` (MM1) | PRD §5 |
| Time | Transaction dates `date` (MM3); system times `timestamptz` (no precision modifier) | design-postgres-tables |
| Flexible fields | `jsonb NOT NULL` + `jsonb_typeof` check | design-postgres-tables (JSONB guidance) |
| Audit columns | `created_at timestamptz NOT NULL DEFAULT now()`; editable tables add `updated_at` and `row_version integer NOT NULL DEFAULT 1` | D8 |
| Tenant column | `user_id uuid NOT NULL … ON DELETE CASCADE`; anonymised tables use nullable `user_id … ON DELETE SET NULL` (`ai.llm_usage`, `ai.guardrail_events`, `ops.dead_letters`, `ops.audit_log`; BR-S3) | ARCHITECTURE §5 |
| FK actions between children | **NO ACTION** (checked at end of statement), not RESTRICT, so a user delete can cascade through categories and transactions in one statement. Dependent lookups (`user_rules`, `merchant_category_cache`) use **CASCADE** from categories | [PostgreSQL FK actions](https://www.postgresql.org/docs/current/ddl-constraints.html#DDL-CONSTRAINTS-FK) |
| FK indexes | Every FK has an index whose leading columns match it | design-postgres-tables: "PostgreSQL does not auto-index FK columns"; Supabase `schema-foreign-key-indexes` |
| Rules a `CHECK` can't express | "date not in future" (needs `current_date`), "budget only on an expense category" (cross-table), "the category's group fits the transaction's type" (MM1; checked on every write, including rules and cached AI answers, BR-I6), valid IANA zone → service rules with tests | `CHECK` expressions must be immutable in practice |

---

## 3. Bootstrap, schemas and the entity map

### 3.1 One-time bootstrap (superuser), `db/bootstrap.sql`
`CREATE EXTENSION vector` needs a superuser:
- pgvector is not a trusted extension: its [`vector.control`](https://raw.githubusercontent.com/pgvector/pgvector/master/vector.control) has no `trusted = true`.
- It creates access methods.

Only a superuser or a `BYPASSRLS` role can create `BYPASSRLS` roles ([CREATE ROLE](https://www.postgresql.org/docs/current/sql-createrole.html)). So roles, the database and the extension are created **once, outside Alembic**:
- **Locally:** by the image superuser through an executable **`.sh`** script in `docker-entrypoint-initdb.d` (for example `10-bootstrap.sh`) that runs `psql -v ON_ERROR_STOP=1 -v mc_owner_pw="$MC_OWNER_PW" … -f /bootstrap.sql`. A plain `.sql` file there would run without the `-v` variables, so `:'mc_owner_pw'` would not be replaced ([postgres image docs, "Initialization scripts"](https://hub.docker.com/_/postgres)).
- **In CI:** by the same `psql -v … -f db/bootstrap.sql` step, because service containers can't mount init scripts.

```sql
-- psql -v mc_owner_pw=… -v mc_app_pw=… -v mc_mcp_pw=… -v mc_jobs_pw=… -v mc_readonly_pw=…  (as superuser)
CREATE ROLE mc_owner    LOGIN NOSUPERUSER BYPASSRLS PASSWORD :'mc_owner_pw';   -- migrations/backfills only (choice A: decided)
CREATE ROLE mc_definer  NOLOGIN BYPASSRLS;                                        -- owns SECURITY DEFINER functions (A)
CREATE ROLE mc_app      LOGIN NOBYPASSRLS PASSWORD :'mc_app_pw';
CREATE ROLE mc_mcp      LOGIN NOBYPASSRLS PASSWORD :'mc_mcp_pw';
CREATE ROLE mc_jobs     LOGIN BYPASSRLS   PASSWORD :'mc_jobs_pw';                -- cross-user schedulers (A)
CREATE ROLE mc_readonly LOGIN NOBYPASSRLS PASSWORD :'mc_readonly_pw';
GRANT mc_definer TO mc_owner WITH INHERIT TRUE, SET TRUE;
-- SET TRUE: mc_owner may hand functions to mc_definer (ALTER FUNCTION … OWNER needs SET ROLE to the new owner).
-- INHERIT TRUE: mc_owner keeps the owner's rights over them, so later GRANT / CREATE OR REPLACE / DROP in
-- migrations and downgrades work. Without it they fail: owner rights pass only to members that inherit
-- (https://www.postgresql.org/docs/current/ddl-priv.html). BYPASSRLS is a role attribute and is never inherited.

CREATE DATABASE moneycoach OWNER mc_owner;
\connect moneycoach
REVOKE ALL ON SCHEMA public FROM PUBLIC;                         -- Supabase security-privileges
CREATE SCHEMA ext AUTHORIZATION mc_owner;
CREATE SCHEMA ops AUTHORIZATION mc_owner;   -- here, not in Alembic: Alembic creates ops.alembic_version BEFORE running migration 0001
CREATE EXTENSION vector WITH SCHEMA ext VERSION '1.0.0';
GRANT USAGE ON SCHEMA ext TO mc_app, mc_mcp, mc_jobs, mc_readonly;   -- a new schema grants nothing to other roles

ALTER ROLE mc_owner    SET search_path = ext;     -- DDL from SQLAlchemy/pgvector-python writes a bare VECTOR(768)
ALTER ROLE mc_app      SET search_path = ext;     -- pgvector type and <=> resolve; tables are always schema-qualified
ALTER ROLE mc_mcp      SET search_path = ext;
ALTER ROLE mc_jobs     SET search_path = ext;
ALTER ROLE mc_readonly SET search_path = ext;
```

### 3.2 Schemas (Alembic migration 0001, as `mc_owner`)
```sql
CREATE SCHEMA app       AUTHORIZATION mc_owner;   -- RLS helper functions
CREATE SCHEMA auth      AUTHORIZATION mc_owner;
CREATE SCHEMA auth_api  AUTHORIZATION mc_owner;   -- pre-login SECURITY DEFINER lookups
CREATE SCHEMA money     AUTHORIZATION mc_owner;
CREATE SCHEMA ai        AUTHORIZATION mc_owner;   -- also holds LangGraph checkpoint tables
-- ops is created by bootstrap.sql (it must exist before Alembic writes ops.alembic_version)
CREATE SCHEMA admin_api AUTHORIZATION mc_owner;   -- admin count functions
-- functions start closed to everyone (grant hygiene)
ALTER DEFAULT PRIVILEGES FOR ROLE mc_owner REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
```

### 3.3 Entity map
```mermaid
erDiagram
  USERS ||--o{ REFRESH_TOKENS : has
  USERS ||--|| DATA_VERSIONS : "cache key (MM5)"
  USERS ||--o| TEMPLATES : "owns one (defaults: user_id NULL)"
  TEMPLATES ||--o{ CATEGORIES : contains
  USERS ||--o{ CATEGORIES : owns
  CATEGORIES ||--o{ TRANSACTIONS : "classifies (user_id, category_id)"
  IMPORT_JOBS ||--o{ TRANSACTIONS : "created (user_id, import_job_id)"
  USERS ||--o{ IMPORT_JOBS : runs
  USERS ||--o{ EXPORT_JOBS : runs
  CATEGORIES ||--o{ BUDGETS : "budgeted (versioned by month)"
  CATEGORIES ||--o{ ALERTS : "alerted once per month+threshold"
  ALERTS ||--o| NOTIFICATIONS : raises
  CATEGORIES ||--o{ USER_RULES : "merchant rule"
  CATEGORIES ||--o{ MERCHANT_CATEGORY_CACHE : cached
  USERS ||--o{ DELETED_FINGERPRINTS : remembers
  USERS ||--o{ CHAT_THREADS : has
  CHAT_THREADS ||--o{ CHAT_MESSAGES : contains
  USERS ||--o{ USER_MEMORIES : "approved notes"
  USERS ||--o{ MERCHANT_EMBEDDINGS : has
  KNOWLEDGE_DOCS ||--o{ DOC_CHUNKS : "split into"
  USERS |o--o{ LLM_USAGE : "anonymised on delete"
```
Global (not user-owned) tables: `money.fx_rates`, `ai.knowledge_docs`, `ai.doc_chunks`, `ai.eval_runs`, `ops.outbox`, `ops.processed_messages`, `auth.deleted_users` and LangGraph's checkpoint tables.

---

## 4. Tables (DDL, Alembic migration 0001 as `mc_owner`)

### 4.1 `auth`
```sql
CREATE TABLE auth.users (
  id               uuid PRIMARY KEY DEFAULT uuidv7(),
  email            text NOT NULL CONSTRAINT users_email_chk CHECK (length(email) BETWEEN 3 AND 254),
  password_hash    text NOT NULL,                                     -- Argon2 (BR-A1)
  role             text NOT NULL DEFAULT 'user' CONSTRAINT users_role_chk CHECK (role IN ('user','admin')),
  is_active        boolean NOT NULL DEFAULT true,                     -- BR-A7
  base_currency    text CONSTRAINT users_base_currency_chk CHECK (base_currency ~ '^[A-Z]{3}$'),     -- set once (BR-S1)
  display_currency text CONSTRAINT users_display_currency_chk CHECK (display_currency ~ '^[A-Z]{3}$'),
  timezone         text NOT NULL DEFAULT 'Asia/Kolkata',              -- IANA name, validated in the service
  onboarded_at     timestamptz,
  last_login_at    timestamptz,
  row_version      integer NOT NULL DEFAULT 1,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT users_onboarded_currency_chk CHECK (onboarded_at IS NULL OR base_currency IS NOT NULL)
);   -- the hot MM5 counter lives in money.data_versions (choice B), so this wide row changes rarely
CREATE UNIQUE INDEX users_email_lower_key ON auth.users (lower(email));   -- BR-A1
CREATE INDEX users_created_idx ON auth.users (created_at DESC, id DESC);   -- S15 admin list, newest sign-up first (PRD LR1, LR3)

-- Self-promotion guard: only an admin session can change role or is_active (fix 11)
CREATE FUNCTION app.users_guard() RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
  IF (NEW.role, NEW.is_active) IS DISTINCT FROM (OLD.role, OLD.is_active) AND NOT app.is_admin() THEN
    RAISE EXCEPTION 'admin only' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER users_guard BEFORE UPDATE OF role, is_active ON auth.users
  FOR EACH ROW EXECUTE FUNCTION app.users_guard();

CREATE TABLE auth.refresh_tokens (
  id          uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id     uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  family_id   uuid NOT NULL,                                          -- BR-A3
  token_hash  bytea NOT NULL CONSTRAINT refresh_tokens_hash_chk CHECK (octet_length(token_hash) = 32),
  expires_at  timestamptz NOT NULL,
  used_at     timestamptz,
  revoked_at  timestamptz,
  created_at  timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT refresh_tokens_token_hash_key UNIQUE (token_hash)
);
CREATE INDEX refresh_tokens_user_id_idx   ON auth.refresh_tokens (user_id);
CREATE INDEX refresh_tokens_family_id_idx ON auth.refresh_tokens (family_id);
CREATE INDEX refresh_tokens_expires_idx   ON auth.refresh_tokens (expires_at);       -- daily clean-up (fix 15)

CREATE TABLE auth.deleted_users (                                      -- BR-S4 tombstone; no FK
  user_id            uuid PRIMARY KEY,
  deleted_at         timestamptz NOT NULL DEFAULT now(),
  pending_thread_ids uuid[] NOT NULL DEFAULT '{}',
  cleanup_done_at    timestamptz
);
CREATE INDEX deleted_users_pending_idx ON auth.deleted_users (deleted_at) WHERE cleanup_done_at IS NULL;
```

### 4.2 `money`
```sql
-- MM5 cache-key counter, split out of auth.users (choice B: design-postgres-tables "separate hot/cold columns").
-- Created in the sign-up transaction; bumped last in every money write; never indexed beyond its PK, so updates stay HOT.
CREATE TABLE money.data_versions (
  user_id    uuid PRIMARY KEY REFERENCES auth.users (id) ON DELETE CASCADE,
  version    bigint NOT NULL DEFAULT 0 CONSTRAINT data_versions_version_chk CHECK (version >= 0),
  updated_at timestamptz NOT NULL DEFAULT now()
) WITH (fillfactor = 90);   -- room on each page for HOT updates (design-postgres-tables, update-heavy)

CREATE TABLE money.templates (
  id                 uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id            uuid REFERENCES auth.users (id) ON DELETE CASCADE,   -- NULL = admin default (BR-T1)
  kind               text NOT NULL CONSTRAINT templates_kind_chk CHECK (kind IN ('salaried','student','freelancer','custom')),   -- a user's copy keeps its default's kind; a blank template is 'custom'; sample data picks its persona by kind (PRD BR-T1, F17)
  name               text NOT NULL CONSTRAINT templates_name_chk CHECK (length(btrim(name)) BETWEEN 1 AND 80),
  fields             jsonb NOT NULL DEFAULT '[]' CONSTRAINT templates_fields_chk CHECK (jsonb_typeof(fields) = 'array'),
  default_categories jsonb,
  retired_at         timestamptz,
  row_version        integer NOT NULL DEFAULT 1,
  created_at         timestamptz NOT NULL DEFAULT now(),
  updated_at         timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT templates_defaults_chk CHECK ((user_id IS NULL) = (default_categories IS NOT NULL)),
  CONSTRAINT templates_user_id_id_key UNIQUE (user_id, id)   -- NULLS DISTINCT on purpose: several defaults share user_id NULL
);
CREATE UNIQUE INDEX templates_one_per_user_key ON money.templates (user_id) WHERE user_id IS NOT NULL;   -- BR-T2

CREATE TABLE money.categories (
  id             uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id        uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  template_id    uuid NOT NULL,
  name           text NOT NULL CONSTRAINT categories_name_chk CHECK (length(btrim(name)) BETWEEN 1 AND 60),
  grp            text NOT NULL CONSTRAINT categories_grp_chk CHECK (grp IN ('income','expenses','savings','system')),
  system_kind    text CONSTRAINT categories_system_kind_chk CHECK (system_kind IN ('uncategorised','transfer')),
  sort_order     integer NOT NULL DEFAULT 0,
  archived_at    timestamptz,
  merged_into_id uuid,
  row_version    integer NOT NULL DEFAULT 1,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT categories_system_grp_chk CHECK ((grp = 'system') = (system_kind IS NOT NULL)),
  CONSTRAINT categories_system_not_archived_chk CHECK (system_kind IS NULL OR archived_at IS NULL),   -- BR-T7
  CONSTRAINT categories_user_id_id_key UNIQUE (user_id, id),
  CONSTRAINT categories_template_fkey FOREIGN KEY (user_id, template_id) REFERENCES money.templates (user_id, id) ON DELETE CASCADE,
  CONSTRAINT categories_merged_into_fkey FOREIGN KEY (user_id, merged_into_id) REFERENCES money.categories (user_id, id)
);
CREATE UNIQUE INDEX categories_active_name_key ON money.categories (user_id, lower(name)) WHERE archived_at IS NULL;
CREATE UNIQUE INDEX categories_system_kind_key ON money.categories (user_id, system_kind) WHERE system_kind IS NOT NULL;
CREATE INDEX categories_template_idx ON money.categories (user_id, template_id);
CREATE INDEX categories_merged_into_idx ON money.categories (user_id, merged_into_id) WHERE merged_into_id IS NOT NULL;

CREATE TABLE money.import_jobs (
  id                       uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id                  uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  file_name                text NOT NULL,
  file_sha256              bytea NOT NULL CONSTRAINT import_jobs_sha_chk CHECK (octet_length(file_sha256) = 32),
  storage_key              text NOT NULL,                       -- users/{user_id}/imports/…
  status                   text NOT NULL DEFAULT 'queued'
                           CONSTRAINT import_jobs_status_chk CHECK (status IN ('queued','processing','completed','completed_with_errors','failed')),
  imported_count           integer NOT NULL DEFAULT 0 CHECK (imported_count >= 0),
  matched_existing_count   integer NOT NULL DEFAULT 0 CHECK (matched_existing_count >= 0),
  previously_deleted_count integer NOT NULL DEFAULT 0 CHECK (previously_deleted_count >= 0),
  error_count              integer NOT NULL DEFAULT 0 CHECK (error_count >= 0),
  error_report_key         text,                                -- purged with the upload after 30 days (fix 15)
  failure_reason           text,
  trace_id                 text,
  started_at               timestamptz,
  finished_at              timestamptz,
  file_purged_at           timestamptz,                         -- BR-I12: upload + error report deleted
  created_at               timestamptz NOT NULL DEFAULT now(),
  updated_at               timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT import_jobs_user_id_id_key UNIQUE (user_id, id)
);
CREATE UNIQUE INDEX import_jobs_file_key ON money.import_jobs (user_id, file_sha256) WHERE status <> 'failed';   -- BR-I3
CREATE INDEX import_jobs_user_created_idx ON money.import_jobs (user_id, created_at DESC, id DESC);   -- S8 history paging (LR1, LR3)
CREATE INDEX import_jobs_purge_idx ON money.import_jobs (finished_at) WHERE file_purged_at IS NULL AND finished_at IS NOT NULL;

CREATE TABLE money.export_jobs (
  id             uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id        uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  date_from      date,
  date_to        date,
  status         text NOT NULL DEFAULT 'queued'
                 CONSTRAINT export_jobs_status_chk CHECK (status IN ('queued','processing','ready','expired','failed')),
  storage_key    text,
  expires_at     timestamptz,
  failure_reason text,
  finished_at    timestamptz,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT export_jobs_range_chk CHECK (date_from IS NULL OR date_to IS NULL OR date_from <= date_to),
  CONSTRAINT export_jobs_ready_chk CHECK (status <> 'ready' OR (storage_key IS NOT NULL AND expires_at IS NOT NULL)),
  CONSTRAINT export_jobs_user_id_id_key UNIQUE (user_id, id)
);
CREATE INDEX export_jobs_user_created_idx ON money.export_jobs (user_id, created_at DESC, id DESC);   -- S13 history paging (LR1, LR3)
CREATE INDEX export_jobs_expiry_idx ON money.export_jobs (expires_at) WHERE status = 'ready';

CREATE TABLE money.transactions (
  id                uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id           uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  category_id       uuid NOT NULL,
  type              text NOT NULL CONSTRAINT transactions_type_chk CHECK (type IN ('income','expense','refund','savings','transfer')),
  txn_date          date NOT NULL,
  description       text NOT NULL DEFAULT '' CONSTRAINT transactions_description_chk CHECK (length(description) <= 500),
  merchant_key      text NOT NULL DEFAULT '',
  original_amount   numeric(14,2) NOT NULL CONSTRAINT transactions_amount_chk CHECK (original_amount > 0),
  original_currency text NOT NULL CONSTRAINT transactions_currency_chk CHECK (original_currency ~ '^[A-Z]{3}$'),
  fx_rate           numeric(18,8) CONSTRAINT transactions_fx_rate_chk CHECK (fx_rate > 0),
  fx_rate_date      date,
  base_amount       numeric(14,2) CONSTRAINT transactions_base_amount_chk CHECK (base_amount > 0),
  status            text NOT NULL DEFAULT 'posted' CONSTRAINT transactions_status_chk CHECK (status IN ('posted','rate_pending')),
  source            text NOT NULL CONSTRAINT transactions_source_chk CHECK (source IN ('manual','import','sample')),
  import_job_id     uuid,
  fingerprint       bytea NOT NULL CONSTRAINT transactions_fingerprint_chk CHECK (octet_length(fingerprint) = 32),
  custom_fields     jsonb NOT NULL DEFAULT '{}' CONSTRAINT transactions_custom_fields_chk CHECK (jsonb_typeof(custom_fields) = 'object'),
  description_tsv   tsvector GENERATED ALWAYS AS (to_tsvector('simple', coalesce(description, ''))) STORED,
  row_version       integer NOT NULL DEFAULT 1,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT transactions_conversion_chk CHECK (
    (status = 'posted'       AND base_amount IS NOT NULL AND fx_rate IS NOT NULL AND fx_rate_date IS NOT NULL) OR
    (status = 'rate_pending' AND base_amount IS NULL     AND fx_rate IS NULL     AND fx_rate_date IS NULL)),
  CONSTRAINT transactions_import_chk CHECK ((source = 'import') = (import_job_id IS NOT NULL)),
  CONSTRAINT transactions_category_fkey   FOREIGN KEY (user_id, category_id)   REFERENCES money.categories (user_id, id),
  CONSTRAINT transactions_import_job_fkey FOREIGN KEY (user_id, import_job_id) REFERENCES money.import_jobs (user_id, id)
);
CREATE INDEX transactions_cursor_idx      ON money.transactions (user_id, txn_date DESC, id DESC);   -- BR-L1
CREATE INDEX transactions_category_idx    ON money.transactions (user_id, category_id, txn_date);
CREATE INDEX transactions_fingerprint_idx ON money.transactions (user_id, fingerprint);
CREATE INDEX transactions_merchant_idx    ON money.transactions (user_id, merchant_key);
CREATE INDEX transactions_import_job_idx  ON money.transactions (user_id, import_job_id) WHERE import_job_id IS NOT NULL;
CREATE INDEX transactions_pending_idx     ON money.transactions (user_id, txn_date) WHERE status = 'rate_pending';
-- No GIN index on description_tsv (choice D): under RLS the planner won't use the non-leakproof @@ as an index
-- condition, so keyword search = this user's rows via the indexes above + an @@ filter. The STORED column saves
-- recomputing to_tsvector per search. Never mark ts_match_vq LEAKPROOF. Revisit above ~100k rows per user.

CREATE TABLE money.deleted_fingerprints (
  user_id     uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  fingerprint bytea NOT NULL CHECK (octet_length(fingerprint) = 32),
  deleted_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, fingerprint)
);

CREATE TABLE money.user_rules (
  id           uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id      uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  merchant_key text NOT NULL CHECK (length(merchant_key) > 0),
  category_id  uuid NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT user_rules_merchant_key UNIQUE (user_id, merchant_key),
  CONSTRAINT user_rules_category_fkey FOREIGN KEY (user_id, category_id)
    REFERENCES money.categories (user_id, id) ON DELETE CASCADE          -- fix 9
);
CREATE INDEX user_rules_category_idx ON money.user_rules (user_id, category_id);

CREATE TABLE money.merchant_category_cache (
  user_id      uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  merchant_key text NOT NULL,
  category_id  uuid NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, merchant_key),
  CONSTRAINT merchant_category_cache_category_fkey FOREIGN KEY (user_id, category_id)
    REFERENCES money.categories (user_id, id) ON DELETE CASCADE          -- fix 9
);
CREATE INDEX merchant_category_cache_category_idx ON money.merchant_category_cache (user_id, category_id);

CREATE TABLE money.fx_rates (
  base       text NOT NULL CHECK (base ~ '^[A-Z]{3}$'),
  quote      text NOT NULL CHECK (quote ~ '^[A-Z]{3}$'),
  rate_date  date NOT NULL,
  rate       numeric(18,8) NOT NULL CHECK (rate > 0),
  provider   text NOT NULL DEFAULT 'frankfurter',
  fetched_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (base, quote, rate_date),
  CONSTRAINT fx_rates_pair_chk CHECK (base <> quote)
);

CREATE TABLE money.budgets (
  id             uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id        uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  category_id    uuid NOT NULL,
  amount         numeric(14,2) CONSTRAINT budgets_amount_chk CHECK (amount IS NULL OR amount > 0),
  effective_from date NOT NULL CONSTRAINT budgets_month_chk CHECK (extract(day FROM effective_from) = 1),
  created_at     timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT budgets_version_key UNIQUE (user_id, category_id, effective_from),
  CONSTRAINT budgets_category_fkey FOREIGN KEY (user_id, category_id) REFERENCES money.categories (user_id, id)
);

CREATE TABLE money.alerts (
  id                     uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id                uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  category_id            uuid NOT NULL,
  category_name_snapshot text NOT NULL,
  month                  date NOT NULL CHECK (extract(day FROM month) = 1),
  threshold              smallint NOT NULL CONSTRAINT alerts_threshold_chk CHECK (threshold IN (80, 100)),
  spend_at_fire          numeric(14,2) NOT NULL,
  budget_at_fire         numeric(14,2) NOT NULL,
  created_at             timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT alerts_once_key UNIQUE (user_id, category_id, month, threshold),
  CONSTRAINT alerts_user_id_id_key UNIQUE (user_id, id),
  CONSTRAINT alerts_category_fkey FOREIGN KEY (user_id, category_id) REFERENCES money.categories (user_id, id)
);

CREATE TABLE money.notifications (
  id         uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id    uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  kind       text NOT NULL CONSTRAINT notifications_kind_chk CHECK (kind IN ('budget_warning','budget_exceeded')),
  alert_id   uuid,
  payload    jsonb NOT NULL DEFAULT '{}',
  read_at    timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT notifications_alert_fkey FOREIGN KEY (user_id, alert_id) REFERENCES money.alerts (user_id, id) ON DELETE CASCADE
);
CREATE INDEX notifications_user_created_idx ON money.notifications (user_id, created_at DESC, id DESC);   -- S10 paging (LR1, LR3)
CREATE INDEX notifications_unread_idx ON money.notifications (user_id) WHERE read_at IS NULL;
CREATE INDEX notifications_alert_idx ON money.notifications (user_id, alert_id) WHERE alert_id IS NOT NULL;
```
**Custom fields (BR-T4, BR-T6):** `templates.fields` is an array of `{key, label, type, options, hidden, sort_order}`.
- `key` is a UUID made when the field is created and never changes. `label` is what the user sees and can be renamed.
- `transactions.custom_fields` stores values **by `key`**, so renaming, hiding or reordering a field never orphans old values.
- `type` is `text`, `number`, `date`, `checkbox` or `dropdown`. `options` is a list of strings, for dropdowns only; a transaction stores the chosen string.
- Limits (PRD BR-T11): `label` 1–60 characters, unique within the template ignoring case; a dropdown has at most 20 `options`, each 1–40 characters and unique within the field.
- A Pydantic model checks this shape and these limits on every write; the database `CHECK`s guard only the outer JSON type.

**Archive and restore (PRD BR-T10):** archiving sets `archived_at` and, in the same transaction, adds a `budgets` version with `amount` NULL from the current month if the category has a budget, or sets this month's version to NULL if one exists (`budgets_version_key`, BR-B1), so the budget ends and no alert fires. Restore sets `archived_at` back to NULL. It is refused with 409 when `merged_into_id` is set, and when `categories_active_name_key` would be broken (an active category with the same name). A restored category has no budget until the user sets one.

**Category "in use" (BR-T3, fix 9):** `DELETE /categories/{id}` returns **409** (offering archive or merge) if any transaction, budget or alert references it, **or another category was merged into it** (`categories_merged_into_fkey`). Rules and cached mappings are removed with it (CASCADE). As a backstop, a `23503` foreign-key error on this delete is also mapped to 409, never 500.

### 4.3 `ai`
```sql
CREATE TABLE ai.chat_threads (
  id          uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id     uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  title       text NOT NULL DEFAULT 'New chat' CHECK (length(title) BETWEEN 1 AND 120),   -- set from the first message, first 60 characters (PRD BR-G4)
  row_version integer NOT NULL DEFAULT 1,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  deleted_at  timestamptz,                         -- soft delete; purged after 5 min (choice E)
  CONSTRAINT chat_threads_user_id_id_key UNIQUE (user_id, id)
);
CREATE INDEX chat_threads_user_updated_idx ON ai.chat_threads (user_id, updated_at DESC, id DESC) WHERE deleted_at IS NULL;   -- thread list, latest activity first (LR1, LR3)
CREATE INDEX chat_threads_purge_idx ON ai.chat_threads (deleted_at) WHERE deleted_at IS NOT NULL;                 -- purge job

CREATE TABLE ai.chat_messages (
  id         uuid PRIMARY KEY DEFAULT uuidv7(),          -- time-ordered: the message order (fix 16)
  user_id    uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  thread_id  uuid NOT NULL,
  role       text NOT NULL CONSTRAINT chat_messages_role_chk CHECK (role IN ('user','assistant')),
  content    text NOT NULL,
  sources    jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(sources) = 'array'),
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT chat_messages_thread_fkey FOREIGN KEY (user_id, thread_id) REFERENCES ai.chat_threads (user_id, id) ON DELETE CASCADE
);
-- created_at = now() is the transaction start, so two messages in one transaction tie; order and page by id (uuidv7)
CREATE INDEX chat_messages_thread_idx ON ai.chat_messages (user_id, thread_id, id);

CREATE TABLE ai.user_memories (                          -- BR-G11: notes the user agreed to keep, across chats
  id         uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id    uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  content    text NOT NULL CONSTRAINT user_memories_content_chk CHECK (length(btrim(content)) BETWEEN 1 AND 200),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX user_memories_content_key ON ai.user_memories (user_id, lower(content));   -- no duplicates; also indexes the FK
-- Notes are never edited, only added and deleted, so there is no row_version. "At most 20" is a service rule.
-- S14 lists them all, newest first, with no paging (PRD LR1): at most 20 rows are sorted in memory, so no extra index.

CREATE TABLE ai.knowledge_docs (
  id             uuid PRIMARY KEY DEFAULT uuidv7(),
  slug           text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9-]+$'),   -- made from the title; 409 if taken (PRD F16)
  title          text NOT NULL CONSTRAINT knowledge_docs_title_chk CHECK (length(btrim(title)) BETWEEN 1 AND 120),
  version        integer NOT NULL DEFAULT 1,
  source_key     text NOT NULL,                                   -- docs/{id}/v{version}.md, read by doc-ingest (fix 14)
  content_sha256 bytea NOT NULL CHECK (octet_length(content_sha256) = 32),
  status         text NOT NULL DEFAULT 'indexing'                 -- state of the LATEST upload only; search never filters on it (section 8)
                 CONSTRAINT knowledge_docs_status_chk CHECK (status IN ('indexing','ready','failed')),
  failure_reason text,
  created_by     uuid REFERENCES auth.users (id) ON DELETE SET NULL,
  row_version    integer NOT NULL DEFAULT 1,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX knowledge_docs_created_by_idx ON ai.knowledge_docs (created_by) WHERE created_by IS NOT NULL;

CREATE TABLE ai.doc_chunks (
  id          uuid PRIMARY KEY DEFAULT uuidv7(),
  doc_id      uuid NOT NULL REFERENCES ai.knowledge_docs (id) ON DELETE CASCADE,
  chunk_no    integer NOT NULL CHECK (chunk_no >= 0),
  section     text NOT NULL DEFAULT '',
  content     text NOT NULL,
  token_count integer NOT NULL CHECK (token_count > 0),
  embedding   ext.vector(768) NOT NULL,
  tsv         tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(section, '') || ' ' || content)) STORED,
  CONSTRAINT doc_chunks_doc_chunk_key UNIQUE (doc_id, chunk_no)
);
CREATE INDEX doc_chunks_embedding_idx ON ai.doc_chunks USING hnsw (embedding ext.vector_cosine_ops);
CREATE INDEX doc_chunks_tsv_idx ON ai.doc_chunks USING gin (tsv);   -- no RLS on this table, so the GIN index is usable

CREATE TABLE ai.merchant_embeddings (
  user_id      uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  merchant_key text NOT NULL,
  embedding    ext.vector(768) NOT NULL,
  model        text NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, merchant_key)
);
-- No vector index (choice C): search is exact and per user through the primary key, see section 7.
-- A global HNSW index would be filtered by RLS only after the scan, and pgvector stops iterative scans at
-- hnsw.max_scan_tuples, so one user's few merchants could be missed (pgvector README). Revisit above ~10k merchants per user.

CREATE TABLE ai.eval_runs (
  id             uuid PRIMARY KEY DEFAULT uuidv7(),
  mode           text NOT NULL CONSTRAINT eval_runs_mode_chk CHECK (mode IN ('recorded','live')),   -- both saved from the owner's laptop; CI's test database is thrown away (PRD BR-V2)
  model_id       text NOT NULL,
  prompt_version text NOT NULL,
  git_sha        text NOT NULL,
  scores         jsonb NOT NULL CHECK (jsonb_typeof(scores) = 'object'),   -- {metric: {value, threshold, passed}} (PRD BR-V2); passed = every metric passed
  passed         boolean NOT NULL,
  experiment_url text,
  created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX eval_runs_created_idx ON ai.eval_runs (created_at DESC, id DESC);   -- S18 eval runs paging (LR1, LR3)

CREATE TABLE ai.llm_usage (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id      uuid REFERENCES auth.users (id) ON DELETE SET NULL,
  purpose      text NOT NULL CONSTRAINT llm_usage_purpose_chk CHECK (purpose IN ('categorise','explain','chat','embed','judge')),
  model        text NOT NULL,
  model_family text NOT NULL CONSTRAINT llm_usage_family_chk CHECK (model_family IN ('chat','embed')),
  tokens_in    integer NOT NULL DEFAULT 0 CHECK (tokens_in >= 0),
  tokens_out   integer NOT NULL DEFAULT 0 CHECK (tokens_out >= 0),
  latency_ms   integer CHECK (latency_ms >= 0),
  est_cost     numeric(12,6) NOT NULL DEFAULT 0,
  status       text NOT NULL CONSTRAINT llm_usage_status_chk CHECK (status IN ('ok','error','refused','capped')),
  trace_id     text,
  created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX llm_usage_created_idx ON ai.llm_usage (created_at);
CREATE INDEX llm_usage_user_idx ON ai.llm_usage (user_id, created_at) WHERE user_id IS NOT NULL;

CREATE TABLE ai.guardrail_events (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id     uuid REFERENCES auth.users (id) ON DELETE SET NULL,
  stage       text NOT NULL CONSTRAINT guardrail_events_stage_chk CHECK (stage IN ('input','output')),
  reason_code text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX guardrail_events_created_idx ON ai.guardrail_events (created_at);
CREATE INDEX guardrail_events_user_idx ON ai.guardrail_events (user_id) WHERE user_id IS NOT NULL;
```
**LangGraph checkpoint tables:** `checkpoints`, `checkpoint_blobs`, `checkpoint_writes` and `checkpoint_migrations` are created in schema `ai` by `AsyncPostgresSaver.setup()`.
- **How it runs:** as `mc_owner`, on an **autocommit** connection with `search_path=ai`, outside Alembic's transaction, because `setup()` runs `CREATE INDEX CONCURRENTLY`.
- **A deploy step right after `setup()`:**
  ```sql
  GRANT SELECT, INSERT, UPDATE, DELETE ON ai.checkpoints, ai.checkpoint_blobs, ai.checkpoint_writes TO mc_app;
  GRANT SELECT, DELETE ON ai.checkpoints, ai.checkpoint_blobs, ai.checkpoint_writes TO mc_jobs;   -- fix 5
  REVOKE ALL ON ai.checkpoints, ai.checkpoint_blobs, ai.checkpoint_writes, ai.checkpoint_migrations FROM mc_readonly;
  -- checkpoints hold chat content and have no RLS, so the debug role must not get them through the default privileges
  ```

### 4.4 `ops`
```sql
CREATE TABLE ops.outbox (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  topic        text NOT NULL,
  msg_key      text NOT NULL,
  payload      jsonb NOT NULL,
  headers      jsonb NOT NULL DEFAULT '{}',
  created_at   timestamptz NOT NULL DEFAULT now(),
  published_at timestamptz
);
CREATE INDEX outbox_unpublished_idx ON ops.outbox (id) WHERE published_at IS NULL;
CREATE INDEX outbox_published_idx   ON ops.outbox (published_at) WHERE published_at IS NOT NULL;

CREATE TABLE ops.processed_messages (
  consumer_group text NOT NULL,
  message_id     text NOT NULL,
  processed_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (consumer_group, message_id)
);
CREATE INDEX processed_messages_at_idx ON ops.processed_messages (processed_at);

CREATE TABLE ops.dead_letters (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  topic          text NOT NULL,
  consumer_group text NOT NULL,                  -- transactions.changed has two groups, so the topic alone can't say which failed
  msg_key        text,
  user_id        uuid REFERENCES auth.users (id) ON DELETE SET NULL,
  job_id         uuid,   -- S19 exact search scans at most 7 days of rows, so no index (PRD F16)
  ce_type        text NOT NULL,                  -- 'unknown' when a malformed message has no readable ce_type
  reason         text NOT NULL,                  -- a fixed code + SQLSTATE, never exception text (BR-AD1)
  attempts       smallint NOT NULL CHECK (attempts > 0),
  created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX dead_letters_created_idx ON ops.dead_letters (created_at DESC, id DESC);   -- S19 paging (LR1, LR3)
CREATE INDEX dead_letters_user_idx ON ops.dead_letters (user_id) WHERE user_id IS NOT NULL;

CREATE TABLE ops.audit_log (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  actor_user_id uuid REFERENCES auth.users (id) ON DELETE SET NULL,
  action        text NOT NULL CONSTRAINT audit_log_action_chk CHECK (action IN
                ('user_disabled','user_enabled','template_created','template_updated','template_retired',
                 'doc_uploaded','doc_replaced','doc_deleted')),
  target_type   text NOT NULL CONSTRAINT audit_log_target_chk CHECK (target_type IN ('user','template','doc')),
  target_id     uuid,
  details       jsonb NOT NULL DEFAULT '{}',
  created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_log_created_idx ON ops.audit_log (created_at DESC);
CREATE INDEX audit_log_target_idx  ON ops.audit_log (target_type, target_id);
CREATE INDEX audit_log_actor_idx   ON ops.audit_log (actor_user_id) WHERE actor_user_id IS NOT NULL;
```

**Late writes for a just-deleted user (fix 8):** a dead letter or a usage/guardrail row written after the user is gone would hit an FK error, and a failing DLQ write would loop. These inserts resolve the user link at insert time:
```sql
INSERT INTO ops.dead_letters (topic, consumer_group, msg_key, user_id, job_id, ce_type, reason, attempts)
SELECT :topic, :consumer_group, CASE WHEN u.id IS NULL THEN NULL ELSE :msg_key END, u.id, :job_id, :ce_type, :reason, :attempts
FROM (SELECT) AS d LEFT JOIN auth.users u ON u.id = CAST(:uid AS uuid);
-- same pattern for ai.llm_usage and ai.guardrail_events (LLM gateway)
```
The join runs under RLS for `mc_app`/`mc_mcp`, so **`set_config('app.user_id', …)` must run first in the same transaction**. Without it a live user's link would silently become NULL. A test covers this.

---

## 5. Row-level security (D2)

### 5.1 Setting the user
Every request (api), event (worker consumer) and tool call (mcp) runs in **one transaction that first sets the user**. `set_config` takes text, so parameters are cast:
```sql
SELECT set_config('app.user_id', CAST(:user_id AS text), true),   -- true = local: resets at COMMIT/ROLLBACK
       set_config('app.role',    CAST(:role    AS text), true);   -- 'user' | 'admin', from the verified JWT
```
- **If nothing is set**, policies match no rows (fail closed).
- **The autocommit trap:** a `set_config(…, true)` run outside an explicit transaction ends immediately, so a test checks that this yields 0 rows (fix 18).

```sql
-- NULLIF: after an earlier transaction-local setting ends, current_setting(…, true) returns '' in the same session
CREATE FUNCTION app.current_user_id() RETURNS uuid LANGUAGE sql STABLE
  AS $$ SELECT NULLIF(current_setting('app.user_id', true), '')::uuid $$;
CREATE FUNCTION app.is_admin() RETURNS boolean LANGUAGE sql STABLE
  AS $$ SELECT coalesce(current_setting('app.role', true), '') = 'admin' $$;
GRANT USAGE ON SCHEMA app TO mc_app, mc_mcp, mc_readonly;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA app TO mc_app, mc_mcp, mc_readonly;   -- policies run these as the caller
```

### 5.2 Policies
**ENABLE + FORCE on all 18 user-owned tables** (fix 12):
```sql
ALTER TABLE auth.users                    ENABLE ROW LEVEL SECURITY; ALTER TABLE auth.users                    FORCE ROW LEVEL SECURITY;
ALTER TABLE auth.refresh_tokens           ENABLE ROW LEVEL SECURITY; ALTER TABLE auth.refresh_tokens           FORCE ROW LEVEL SECURITY;
ALTER TABLE money.data_versions           ENABLE ROW LEVEL SECURITY; ALTER TABLE money.data_versions           FORCE ROW LEVEL SECURITY;
ALTER TABLE money.templates               ENABLE ROW LEVEL SECURITY; ALTER TABLE money.templates               FORCE ROW LEVEL SECURITY;
ALTER TABLE money.categories              ENABLE ROW LEVEL SECURITY; ALTER TABLE money.categories              FORCE ROW LEVEL SECURITY;
ALTER TABLE money.import_jobs             ENABLE ROW LEVEL SECURITY; ALTER TABLE money.import_jobs             FORCE ROW LEVEL SECURITY;
ALTER TABLE money.export_jobs             ENABLE ROW LEVEL SECURITY; ALTER TABLE money.export_jobs             FORCE ROW LEVEL SECURITY;
ALTER TABLE money.transactions            ENABLE ROW LEVEL SECURITY; ALTER TABLE money.transactions            FORCE ROW LEVEL SECURITY;
ALTER TABLE money.deleted_fingerprints    ENABLE ROW LEVEL SECURITY; ALTER TABLE money.deleted_fingerprints    FORCE ROW LEVEL SECURITY;
ALTER TABLE money.user_rules              ENABLE ROW LEVEL SECURITY; ALTER TABLE money.user_rules              FORCE ROW LEVEL SECURITY;
ALTER TABLE money.merchant_category_cache ENABLE ROW LEVEL SECURITY; ALTER TABLE money.merchant_category_cache FORCE ROW LEVEL SECURITY;
ALTER TABLE money.budgets                 ENABLE ROW LEVEL SECURITY; ALTER TABLE money.budgets                 FORCE ROW LEVEL SECURITY;
ALTER TABLE money.alerts                  ENABLE ROW LEVEL SECURITY; ALTER TABLE money.alerts                  FORCE ROW LEVEL SECURITY;
ALTER TABLE money.notifications           ENABLE ROW LEVEL SECURITY; ALTER TABLE money.notifications           FORCE ROW LEVEL SECURITY;
ALTER TABLE ai.chat_threads               ENABLE ROW LEVEL SECURITY; ALTER TABLE ai.chat_threads               FORCE ROW LEVEL SECURITY;
ALTER TABLE ai.chat_messages              ENABLE ROW LEVEL SECURITY; ALTER TABLE ai.chat_messages              FORCE ROW LEVEL SECURITY;
ALTER TABLE ai.user_memories              ENABLE ROW LEVEL SECURITY; ALTER TABLE ai.user_memories              FORCE ROW LEVEL SECURITY;
ALTER TABLE ai.merchant_embeddings        ENABLE ROW LEVEL SECURITY; ALTER TABLE ai.merchant_embeddings        FORCE ROW LEVEL SECURITY;
```

**Standard owner policy:**
- **Tables:** the 16 user-owned tables other than `auth.users` and `money.templates`: `auth.refresh_tokens`, `money.data_versions`, `money.categories`, `money.import_jobs`, `money.export_jobs`, `money.transactions`, `money.deleted_fingerprints`, `money.user_rules`, `money.merchant_category_cache`, `money.budgets`, `money.alerts`, `money.notifications`, `ai.chat_threads`, `ai.chat_messages`, `ai.user_memories`, `ai.merchant_embeddings`. A table with RLS forced and no policy denies everything ([row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)), so the CI catalog check also fails any RLS table without a policy.
- **Roles:** includes `mc_readonly`, so read-only debugging works once `app.user_id` is set (fix 6). Grants keep that role read-only.
- **Performance:** `(SELECT …)` makes the helper run once per query, not once per row (Supabase `security-rls-performance`).
```sql
CREATE POLICY transactions_owner ON money.transactions
  FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING      (user_id = (SELECT app.current_user_id()))
  WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY chat_messages_owner ON ai.chat_messages
  FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING      (user_id = (SELECT app.current_user_id()))
  WITH CHECK (user_id = (SELECT app.current_user_id()));
-- identical "<table>_owner" policies on the other 14 tables listed above; no admin exception on money data (BR-AD1)
```
**Special cases:**
```sql
-- auth.users
CREATE POLICY users_self_or_admin ON auth.users FOR SELECT TO mc_app, mc_mcp, mc_readonly
  USING (id = (SELECT app.current_user_id()) OR (SELECT app.is_admin()));
CREATE POLICY users_update ON auth.users FOR UPDATE TO mc_app, mc_mcp
  USING (id = (SELECT app.current_user_id()) OR (SELECT app.is_admin()))
  WITH CHECK (id = (SELECT app.current_user_id()) OR (SELECT app.is_admin()));
CREATE POLICY users_signup ON auth.users FOR INSERT TO mc_app                       -- fix 11: no self-made admins
  WITH CHECK (id = (SELECT app.current_user_id()) AND (role = 'user' OR (SELECT app.is_admin())));
-- Sign-up: the app makes the ID (Python 3.14 uuid.uuid7()) and runs set_config('app.user_id', …) BEFORE the INSERT;
-- the uuidv7() default can't be used here because the policy checks id = current user. In the same transaction it
-- inserts money.data_versions. The template copy and its categories (including the two system ones) are created later,
-- in one transaction, by POST /me/onboarding (J1, BR-T1, BR-T7). "Email taken" comes only from 23505 on
-- users_email_lower_key, because RLS hides other users' rows.
CREATE POLICY users_delete_self ON auth.users FOR DELETE TO mc_app                  -- BR-S2; without it DELETE hits 0 rows
  USING (id = (SELECT app.current_user_id()));

-- money.templates: defaults readable by all; only admins write defaults
CREATE POLICY templates_read  ON money.templates FOR SELECT TO mc_app, mc_mcp, mc_readonly
  USING (user_id IS NULL OR user_id = (SELECT app.current_user_id()));
CREATE POLICY templates_write ON money.templates FOR ALL TO mc_app
  USING      (user_id = (SELECT app.current_user_id()) OR (user_id IS NULL AND (SELECT app.is_admin())))
  WITH CHECK (user_id = (SELECT app.current_user_id()) OR (user_id IS NULL AND (SELECT app.is_admin())));
```
- **Referential actions:** `ON DELETE CASCADE` / `SET NULL` and FK checks are not filtered by RLS ([row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)).
- **Not under RLS** (global or system tables, protected by grants and route checks):
  - `money.fx_rates`, `ai.knowledge_docs`, `ai.doc_chunks`, `ai.eval_runs`
  - `ai.llm_usage`, `ai.guardrail_events`
  - `ops.*`, `auth.deleted_users`
  - the LangGraph checkpoint tables
- **CI catalog check (fix 12):** fails if any table in `auth`, `money` or `ai` outside that list lacks `relrowsecurity AND relforcerowsecurity`.

### 5.3 Before the user is known (login, refresh)
These functions are `SECURITY DEFINER` and follow the skill's rules: in a non-exposed schema, `SET search_path = ''`, and execute revoked from `PUBLIC`.
- **Owner:** `mc_definer`, a `NOLOGIN` role with `BYPASSRLS` and `SELECT` on exactly 3 tables, so the functions never run with DDL rights (choice A: decided).
- **Ownership transfer:** `ALTER FUNCTION … OWNER TO mc_definer` requires that `mc_owner` can `SET ROLE mc_definer` (granted in bootstrap) and that `mc_definer` has `CREATE` on the schema, granted briefly ([ALTER FUNCTION](https://www.postgresql.org/docs/current/sql-alterfunction.html); fix 2). All three functions (this section and 5.4) are transferred in **one window at the end of 5.4**, after their `EXECUTE` grants.
```sql
GRANT USAGE ON SCHEMA auth, money TO mc_definer;
GRANT SELECT ON auth.users, auth.refresh_tokens, money.transactions TO mc_definer;

CREATE FUNCTION auth_api.login_lookup(p_email text)
RETURNS TABLE (id uuid, password_hash text, role text, is_active boolean)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $$ SELECT u.id, u.password_hash, u.role, u.is_active FROM auth.users u WHERE lower(u.email) = lower(p_email) $$;

CREATE FUNCTION auth_api.refresh_lookup(p_hash bytea)
RETURNS TABLE (id uuid, user_id uuid, family_id uuid, expires_at timestamptz, used_at timestamptz, revoked_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $$ SELECT t.id, t.user_id, t.family_id, t.expires_at, t.used_at, t.revoked_at FROM auth.refresh_tokens t WHERE t.token_hash = p_hash $$;

GRANT USAGE ON SCHEMA auth_api TO mc_app;
GRANT EXECUTE ON FUNCTION auth_api.login_lookup(text), auth_api.refresh_lookup(bytea) TO mc_app;   -- before the transfer
```
Once the user is known, the API sets `app.user_id`, and the atomic refresh `UPDATE … WHERE used_at IS NULL RETURNING` (ARCHITECTURE §11) runs under RLS.

### 5.4 Admin counts without money data (BR-AD1)
```sql
CREATE FUNCTION admin_api.user_overview()
RETURNS TABLE (user_id uuid, email text, role text, is_active boolean, created_at timestamptz,
               last_login_at timestamptz, transaction_count bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $$ SELECT u.id, u.email, u.role, u.is_active, u.created_at, u.last_login_at,
             (SELECT count(*) FROM money.transactions t WHERE t.user_id = u.id)
      FROM auth.users u
      WHERE coalesce(current_setting('app.role', true), '') = 'admin' $$;
GRANT USAGE ON SCHEMA admin_api TO mc_app;
GRANT EXECUTE ON FUNCTION admin_api.user_overview() TO mc_app;   -- before the transfer

-- One ownership window for all three definer functions (existing grants carry over to the new owner)
GRANT USAGE, CREATE ON SCHEMA auth_api, admin_api TO mc_definer;
ALTER FUNCTION auth_api.login_lookup(text)    OWNER TO mc_definer;
ALTER FUNCTION auth_api.refresh_lookup(bytea) OWNER TO mc_definer;
ALTER FUNCTION admin_api.user_overview()      OWNER TO mc_definer;
REVOKE CREATE ON SCHEMA auth_api, admin_api FROM mc_definer;
```

---

## 6. Roles, grants and connections (D3, D9)

### 6.1 Roles
| Role | Login | Used by | Privileges | RLS |
|---|---|---|---|---|
| `mc_owner` | yes, migrations only | Alembic, LangGraph `setup()`, data backfills | owns every schema and table; the 3 definer functions are owned by `mc_definer` (which it can act as), and the pgvector objects by the superuser | **`BYPASSRLS`** (fix 3): with `FORCE` on and no owner policy, a backfill would otherwise change 0 rows ([row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)). Never used at runtime (choice A: decided) |
| `mc_app` | yes | api, worker consumers, outbox relay | DML on app tables; `EXECUTE` on `app`, `auth_api`, `admin_api` | enforced (`NOBYPASSRLS`) |
| `mc_mcp` | yes | MCP server | column-limited `SELECT` on `auth.users`; `SELECT` on the tables its tools read; `INSERT/UPDATE` on `money.budgets`; `INSERT` and `SELECT (id)` on `ops.outbox`, `ai.llm_usage`, `ai.guardrail_events`; `SELECT, UPDATE` on `money.data_versions` | enforced |
| `mc_jobs` | yes | worker **schedulers** only | only what the cross-user jobs touch (section 6.2) | `BYPASSRLS` (choice A: decided) |
| `mc_readonly` | yes | the owner, debugging in psql | `SELECT` | enforced; included in the policies, so setting `app.user_id` shows that user's rows |
| `mc_definer` | **no** | owns the `auth_api` / `admin_api` functions | `SELECT` on `auth.users`, `auth.refresh_tokens`, `money.transactions` | `BYPASSRLS` (choice A: decided) |

```sql
GRANT USAGE ON SCHEMA auth, money, ai, ops TO mc_app, mc_mcp, mc_jobs, mc_readonly;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA auth, money, ai, ops TO mc_app;
REVOKE ALL ON ops.alembic_version FROM mc_app, mc_mcp, mc_jobs, mc_readonly;     -- fix 17
REVOKE UPDATE, DELETE ON ops.audit_log FROM mc_app;                              -- append-only (BR-AD2) …
GRANT  UPDATE (target_id) ON ops.audit_log TO mc_app;                            -- … except clearing a deleted user's ID
GRANT SELECT ON ALL TABLES IN SCHEMA auth, money, ai, ops TO mc_readonly;
REVOKE ALL ON ops.alembic_version FROM mc_readonly;
ALTER DEFAULT PRIVILEGES FOR ROLE mc_owner IN SCHEMA auth, money, ai, ops
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO mc_app;
ALTER DEFAULT PRIVILEGES FOR ROLE mc_owner IN SCHEMA auth, money, ai, ops
  GRANT SELECT ON TABLES TO mc_readonly;                                         -- fix 6

-- mc_mcp: exactly what the MCP tools need (BR-M1); no password_hash, email or role (fix 11)
GRANT SELECT (id, base_currency, display_currency, timezone, is_active) ON auth.users TO mc_mcp;
GRANT SELECT, UPDATE ON money.data_versions TO mc_mcp;                          -- MM5 bump after set_budget
GRANT SELECT ON money.categories, money.transactions, money.budgets, money.fx_rates,
                ai.knowledge_docs, ai.doc_chunks, ai.merchant_embeddings TO mc_mcp;
GRANT INSERT, UPDATE ON money.budgets TO mc_mcp;
GRANT INSERT ON ops.outbox, ai.llm_usage, ai.guardrail_events TO mc_mcp;
-- SQLAlchemy adds RETURNING <primary key> to single-row INSERTs on PostgreSQL, and RETURNING needs SELECT on those
-- columns (https://www.postgresql.org/docs/current/sql-insert.html). Without this, set_budget's outbox insert is refused.
-- These three tables are written with a Core insert(), not as ORM objects: the ORM would also read back server
-- defaults such as created_at (eager_defaults = "auto"), which this grant does not allow.
GRANT SELECT (id) ON ops.outbox, ai.llm_usage, ai.guardrail_events TO mc_mcp;
```
**Admin seeds (fix 13):** the seed and the `create-admin` command set `app.role = 'admin'` (and `app.user_id` for user data), so default templates pass `templates_write` and every row passes RLS like a real write.

### 6.2 Cross-user jobs (`mc_jobs`)
| Job (ARCHITECTURE §6) | Grants |
|---|---|
| rate_pending retry (MM6) → MM5 write | `SELECT (id, base_currency, timezone)` on `auth.users`; `SELECT, UPDATE` on `money.data_versions` (fix 4: `UPDATE … WHERE` needs `SELECT` on the columns it reads, [UPDATE](https://www.postgresql.org/docs/current/sql-update.html)); `SELECT, UPDATE` on `money.transactions`; `SELECT, INSERT` on `money.fx_rates` (`ON CONFLICT DO NOTHING`); `INSERT` on `ops.outbox` |
| outbox, processed-message and dead-letter clean-up (7 d) | `SELECT, DELETE` on `ops.outbox`, `ops.processed_messages`, `ops.dead_letters` |
| re-queue import and export jobs still `queued` after 30 minutes | `SELECT` on `money.import_jobs`, `money.export_jobs`; `SELECT, INSERT` on `ops.outbox` (all granted in other rows of this table) |
| upload + error-report purge (30 d), export expiry (24 h) | `SELECT, UPDATE` on `money.import_jobs`, `money.export_jobs` |
| expired refresh tokens (daily) | `SELECT, DELETE` on `auth.refresh_tokens` (fix 15) |
| deleted-account clean-up: only once `deleted_at` is **older than 5 minutes** (choice E), so any reply that was running has ended; `cleanup_done_at` is set only by a run at least **20 minutes** after the deletion, so a file written by a long import is removed too | `SELECT, UPDATE` on `auth.deleted_users`; checkpoint tables `SELECT, DELETE` (post-`setup()` grant, section 4.3) |
| soft-deleted thread purge (every minute): threads with `deleted_at < now() - interval '5 minutes'`, oldest first, 100 at a time → `adelete_thread()`, then `DELETE` the row | `SELECT, DELETE` on `ai.chat_threads` (messages go by FK cascade); checkpoint tables `SELECT, DELETE` |
| embedding catch-up (hourly): embeds merchants (`merchant_key <> ''`) that have no `merchant_embeddings` row, and re-queues knowledge documents still `indexing` after 1 hour (section 8) | `SELECT, INSERT` on `ai.merchant_embeddings`; `INSERT, SELECT (id)` on `ai.llm_usage` (the gateway's usage row); `SELECT` on `ai.knowledge_docs`; already granted above: `SELECT` on `money.transactions`, `SELECT` and `INSERT` on `ops.outbox` |

The rate retry is guarded, so it can't overwrite an edit made meanwhile (fix 19):
```sql
UPDATE money.transactions
SET fx_rate = :r, fx_rate_date = :d, base_amount = :b, status = 'posted', row_version = row_version + 1, updated_at = now()
WHERE id = :id AND status = 'rate_pending' AND row_version = :seen
RETURNING category_id, txn_date;      -- 0 rows → skip; the row changed since it was read
```
Jobs process one user at a time and write the same outbox and version rows as any other write.

### 6.3 Connections and timeouts
Supabase `conn-pooling` gives a pool-size formula of **(CPU cores × 2) + spindle count**, about **13** on the 6-core laptop. Measure with `pg_stat_activity`.

| Connection | Role | Size |
|---|---|---|
| api pool (SQLAlchemy async, psycopg) | `mc_app` | 5 |
| api: LangGraph checkpointer pool (`autocommit=True`, `row_factory=dict_row`, `options='-c search_path=ai'`) | `mc_app` | 2 |
| worker consumers pool | `mc_app` | 2 |
| outbox relay: **dedicated** connection holding the session advisory lock | `mc_app` | 1 |
| schedulers: **dedicated** connection holding the scheduler advisory lock and running the jobs | `mc_jobs` | 1 |
| schedulers: LangGraph saver for `adelete_thread()` (`autocommit`, `search_path=ai`; fix 5) | `mc_jobs` | 1 |
| mcp pool | `mc_mcp` | 1 |
| **Total** | | **13**, a starting point to measure, far below PostgreSQL's default `max_connections` of 100 |

```sql
-- part of bootstrap.sql (superuser): mc_owner may not change other roles
ALTER ROLE mc_app  SET idle_in_transaction_session_timeout = '30s';
ALTER ROLE mc_app  SET statement_timeout = '10s';
ALTER ROLE mc_app  SET lock_timeout = '3s';
ALTER ROLE mc_mcp  SET statement_timeout = '5s';
ALTER ROLE mc_mcp  SET idle_in_transaction_session_timeout = '30s';
ALTER ROLE mc_jobs SET statement_timeout = '60s';
ALTER ROLE mc_jobs SET idle_in_transaction_session_timeout = '60s';
```
- **No external call inside a transaction:** no Gemini, Frankfurter, R2 or Kafka call happens while a transaction is open (Supabase `lock-short-transactions`).
- **Prepared statements:** if PgBouncer in transaction mode is added in Phase 2, set psycopg `prepare_threshold=None` (Supabase `conn-prepared-statements`).
- **PgBouncer never carries advisory locks:** in transaction mode, session-level advisory locks are listed as "Never" supported ([PgBouncer features](https://www.pgbouncer.org/features.html)). So only the pooled request and consumer connections go through PgBouncer. The outbox relay's and the schedulers' dedicated connections (which hold the session advisory locks that keep one instance running), and the LangGraph autocommit connections, connect straight to PostgreSQL. Otherwise two relays could run and publish events twice and out of order.

---

## 7. Key queries and the index each uses
Bind parameters are written with `CAST(:p AS type)`, because SQLAlchemy `text()` does not parse `:p::type` (fix 18). Each query is checked with `EXPLAIN (ANALYZE, BUFFERS)` on the 5,000-row seed.

```sql
-- BR-L1 keyset pagination → transactions_cursor_idx (row-comparison operators are leakproof, so usable under RLS)
-- returns every field the edit form (S7) and the "always use" prompt (BR-L3) need, so no "get one" call exists
SELECT id, txn_date, description, merchant_key, type, category_id, original_amount, original_currency,
       fx_rate, fx_rate_date, base_amount, status, source, custom_fields, row_version
FROM money.transactions
WHERE user_id = (SELECT app.current_user_id())
  AND (txn_date, id) < (CAST(:cursor_date AS date), CAST(:cursor_id AS uuid))
ORDER BY txn_date DESC, id DESC
LIMIT 51;            -- page size 50 + 1: a 51st row means "there is a next page" (next_cursor from row 50); it is not returned

-- LR1–LR3 keyset paging for the other growing lists: 20 rows + 1, newest first, id as tie-breaker.
-- The first page leaves out the cursor condition. Example: S10 notifications → notifications_user_created_idx
SELECT id, kind, payload, read_at, created_at
FROM money.notifications
WHERE user_id = (SELECT app.current_user_id())
  AND (created_at, id) < (CAST(:cursor_ts AS timestamptz), CAST(:cursor_id AS uuid))
ORDER BY created_at DESC, id DESC
LIMIT 21;
-- The same shape serves import_jobs (S8), export_jobs (S13), dead_letters (S19), eval_runs (S18) and auth.users (S15),
-- each with its index from section 4. S11 chat list → chat_threads_user_updated_idx:
--   WHERE user_id = … AND deleted_at IS NULL AND (updated_at, id) < (:cursor_ts, :cursor_id) ORDER BY updated_at DESC, id DESC
-- S18 daily usage pages on the day (newest first) over llm_usage_created_idx. A day is a UTC day (PRD LR2a):
--   GROUP BY date_trunc('day', created_at AT TIME ZONE 'UTC'), with the cursor on that day.
-- S11 messages, 20 per load (PRD LR2) → chat_messages_thread_idx:
--   WHERE user_id = … AND thread_id = :thread AND id < CAST(:cursor_id AS uuid) ORDER BY id DESC LIMIT 21
-- S16 / S17 are not paged (PRD LR1): ORDER BY lower(name), id on money.templates and ORDER BY lower(title), id on
--   ai.knowledge_docs. No index: a handful of rows, sorted in memory.
-- Unverified: that the timestamptz row comparison is leakproof, so RLS still lets the index be used as with BR-L1.
-- The EXPLAIN check in the section 13 paging test settles it.

-- MM2 dashboard totals → transactions_category_idx / transactions_cursor_idx
SELECT category_id,
       sum(base_amount) FILTER (WHERE type = 'income')  AS income,
       sum(base_amount) FILTER (WHERE type = 'expense') AS expense,
       sum(base_amount) FILTER (WHERE type = 'refund')  AS refund,
       sum(base_amount) FILTER (WHERE type = 'savings') AS savings
FROM money.transactions
WHERE user_id = (SELECT app.current_user_id())
  AND txn_date >= CAST(:month_start AS date) AND txn_date < CAST(:next_month_start AS date)
  AND status = 'posted' AND type <> 'transfer'
GROUP BY category_id;

-- BR-C2 rate for a transaction date → fx_rates primary key.
-- A stored rate is trusted only if rate_date = the transaction date, or that month is marked covered (Redis fx:range),
-- or the date is today and fx:today is set. Otherwise call Frankfurter first: for a weekend or holiday it returns the
-- previous working day itself. If the call fails → rate_pending. Without this check, an old stored rate would be used silently.
SELECT rate FROM money.fx_rates
WHERE base = :base AND quote = :quote AND rate_date <= CAST(:txn_date AS date)
ORDER BY rate_date DESC LIMIT 1;

-- BR-B1 budget in force for a month → budgets_version_key
SELECT DISTINCT ON (category_id) category_id, amount
FROM money.budgets
WHERE user_id = (SELECT app.current_user_id()) AND effective_from <= CAST(:month_start AS date)
ORDER BY category_id, effective_from DESC;

-- BR-B4 alert once; same transaction as the notification + processed_messages rows
INSERT INTO money.alerts (user_id, category_id, category_name_snapshot, month, threshold, spend_at_fire, budget_at_fire)
VALUES (CAST(:uid AS uuid), CAST(:cat AS uuid), :name, CAST(:month AS date), :threshold, :spend, :budget)
ON CONFLICT ON CONSTRAINT alerts_once_key DO NOTHING
RETURNING id;

-- D8 optimistic edit; a changed amount, currency or date recomputes the conversion in Python first (fix 10), and a
-- changed description recomputes merchant_key (MM4). source and import_job_id never change.
-- fingerprint: frozen for imported and sample rows. For source = 'manual', a changed date, amount, currency, type or
-- merchant_key also sets a new fingerprint (next free occurrence number, not counting this row itself, BR-I4);
-- the old one goes into money.deleted_fingerprints (ON CONFLICT DO NOTHING) only if an import finished after this row
-- was created (BR-C8).
UPDATE money.transactions
SET category_id = CAST(:category_id AS uuid), type = :type, txn_date = CAST(:txn_date AS date),
    description = :description, merchant_key = :merchant_key, custom_fields = CAST(:custom_fields AS jsonb),
    original_amount = :amount, original_currency = :currency,
    fx_rate = :fx_rate, fx_rate_date = CAST(:fx_rate_date AS date), base_amount = :base_amount, status = :status,
    row_version = row_version + 1, updated_at = now()
WHERE id = CAST(:id AS uuid) AND user_id = (SELECT app.current_user_id()) AND row_version = :if_match
RETURNING row_version;                -- 0 rows → run the next query to tell 404 from 412

-- D8 after 0 rows: is the row there for this user? (RLS hides other users' rows)
SELECT 1 FROM money.transactions WHERE id = CAST(:id AS uuid);      -- no row → 404; a row → 412 Precondition Failed
-- for ai.chat_threads, both statements also need AND deleted_at IS NULL, so a deleted thread is a 404
```

**MM5a outbox relay (fix 7).** It runs as `mc_app` on a dedicated connection, with no row locks held during the Kafka call:
1. On start-up and after every reconnect, until it succeeds: `SELECT pg_try_advisory_lock(hashtext('outbox-relay'));`. Only the lock holder runs (Supabase `lock-advisory`).
2. Read a batch, outside any long transaction:
   ```sql
   SELECT id, topic, msg_key, payload, headers FROM ops.outbox
   WHERE published_at IS NULL ORDER BY id LIMIT 100;
   ```
3. Produce the batch to Kafka. No transaction is open.
4. Mark it published in one short transaction:
   ```sql
   UPDATE ops.outbox SET published_at = now() WHERE id = ANY(CAST(:ids AS bigint[]));
   ```

A crash between steps 3 and 4 re-sends the batch, which the at-least-once consumers already handle.

**BR-R3 hybrid search (documents)** uses the GIN and HNSW indexes on `doc_chunks`, with RRF k = 60. It needs no status filter: `doc_chunks` only ever holds complete, live versions, because `doc-ingest` swaps a document's chunks in one transaction (section 8). So a document stays searchable while its replacement is indexed, and if the replacement fails:
```sql
WITH kw AS (
  SELECT c.id, row_number() OVER (ORDER BY ts_rank_cd(c.tsv, q) DESC) AS r
  FROM ai.doc_chunks c, websearch_to_tsquery('english', :query) q
  WHERE c.tsv @@ q
  ORDER BY ts_rank_cd(c.tsv, q) DESC LIMIT 20),
vec AS (
  SELECT id, 1 - dist AS similarity, row_number() OVER (ORDER BY dist) AS r
  FROM (SELECT c.id, c.embedding OPERATOR(ext.<=>) CAST(:qvec AS ext.vector) AS dist
        FROM ai.doc_chunks c
        ORDER BY c.embedding OPERATOR(ext.<=>) CAST(:qvec AS ext.vector)
        LIMIT 20) top)
SELECT c.id, c.doc_id, d.title, c.section, c.content,     -- title + section = the citation (BR-R5)
       coalesce(1.0 / (60 + kw.r), 0) + coalesce(1.0 / (60 + vec.r), 0) AS rrf,
       vec.similarity                                     -- the weak-result check uses the highest value (BR-R5, BR-R8)
FROM kw FULL JOIN vec USING (id)
JOIN ai.doc_chunks c ON c.id = coalesce(kw.id, vec.id)
JOIN ai.knowledge_docs d ON d.id = c.doc_id
ORDER BY rrf DESC LIMIT 20;                               -- always 20; code keeps the best 5, after reranking if it is on (BR-R7)
```
- **Text-search config:** queries use the same config as the column: `'english'` for `doc_chunks`, `'simple'` for `transactions` (design-postgres-tables).
- **Transaction search (BR-R4):** the same RRF pattern, fused at the merchant-key level, under RLS. Its vector half is an **exact per-user search** (choice C), always 100% recall:
  ```sql
  SELECT merchant_key, embedding OPERATOR(ext.<=>) CAST(:qvec AS ext.vector) AS dist
  FROM ai.merchant_embeddings
  WHERE user_id = (SELECT app.current_user_id())       -- primary-key range scan, then sort
  ORDER BY dist
  LIMIT 20;
  ```
  The keyword half reads only the current user's rows (choice D: no GIN index, because RLS blocks its use):
  ```sql
  SELECT merchant_key, max(ts_rank_cd(description_tsv, q)) AS score
  FROM money.transactions, websearch_to_tsquery('simple', :query) q
  WHERE user_id = (SELECT app.current_user_id()) AND description_tsv @@ q AND merchant_key <> ''
  GROUP BY merchant_key ORDER BY score DESC LIMIT 20;
  ```

---

## 8. Write rules, transactions and locking
| Rule | Design | Source |
|---|---|---|
| MM5 / MM5a | One transaction: data change → `ops.outbox` insert → **last**, `UPDATE money.data_versions SET version = version + 1, updated_at = now() WHERE user_id = …` | ARCHITECTURE §5 |
| Check-then-insert (sample data) | `SELECT … FROM money.data_versions WHERE user_id = … FOR UPDATE` serialises that user's writers, then re-check | ARCHITECTURE §5 |
| Assigning a category to transactions (entry, edit, bulk, import, re-categorise) | First lock the category rows, in ID order: `SELECT id, archived_at, merged_into_id FROM money.categories WHERE id = ANY(…) ORDER BY id FOR SHARE`. If one was merged, follow `merged_into_id` until an active category is found, and lock that one too; if one was archived, imports and re-categorise use Uncategorised, and the form gets 422. **For an edit this applies only when the category changes:** keeping the current one is always allowed, so old entries in an archived category stay editable (BR-T3). Merge and archive take `FOR UPDATE` on their categories first, in ID order. The foreign key alone doesn't help: its lock doesn't block archiving ([row locks](https://www.postgresql.org/docs/current/explicit-locking.html#LOCKING-ROWS)) | BR-T8, BR-T9 |
| Re-categorise must not overwrite the user | Each update has `AND category_id = :uncategorised AND row_version = :seen`; 0 rows → skip the row | D8, BR-I10 |
| Entries typed during an import | The final import transaction checks fingerprints against the database again before inserting | BR-I4 |
| Merge when both categories have budgets | The source gets a budget row with `amount = NULL` for the current month, so its budget ends and its history stays | BR-T8, BR-B1 |
| Every database limit is checked in Python first | Lengths, amount ranges, minor units, currency, converted amount > 0, no control characters. A bad import row goes to the error report; manual entry gets 422; the rate retry skips such a row, logs its ID and continues | BR-I5 |
| Bulk import (BR-I13) | One transaction per job; rows in batches of ~1,000 per `INSERT`; counts, status, outbox, version bump and `processed_messages` in the same transaction | Supabase `data-batch-inserts`; design-postgres-tables (insert-heavy) |
| Deadlock avoidance | Consistent lock order: categories first, then transaction rows by `id` (`ORDER BY id FOR UPDATE`), the `data_versions` row last | Supabase `lock-deadlock-prevention` |
| Upserts | `ON CONFLICT` against full unique constraints or PKs only | design-postgres-tables (upsert-friendly; correction 2) |
| Duplicate upload race (BR-I3) | Unique violation `23505` on `import_jobs_file_key` → **409** | correction 2: a partial unique index is an arbiter only with a matching `WHERE`, so this path uses the error |
| N+1 | Batch lookups with `= ANY(CAST(:ids AS uuid[]))` | Supabase `data-n-plus-one` |
| Optimistic locking (D8) | `row_version` + `If-Match` on users, templates, categories, transactions, chat_threads (rename), knowledge_docs. **0 rows updated → look the ID up under RLS: no row → 404, a row → 412.** The API contract is in ARCHITECTURE §8 | RFC 9110 §13.1.1, §15.5.13; PRD §11 (404 for others' IDs) |
| What bumps `row_version` | Changes to what the user sees or edits. System-only writes don't: `last_login_at`, a thread's `updated_at`, a document's indexing `status`. Otherwise a login or a finished index would cause a false 412 | D8 |
| Replacing a knowledge document (BR-R6) | `PUT` stores the new file, sets `version = version + 1`, `status = 'indexing'`, and writes the outbox event. `doc-ingest` embeds everything **first**, then runs one transaction: `UPDATE ai.knowledge_docs SET status = 'ready', failure_reason = NULL, updated_at = now() WHERE id = :id AND version = :v AND status = 'indexing'` (0 rows → an older or repeated event, so stop) → delete the old chunks → insert the new ones → `processed_messages`. On failure only `status = 'failed'` is written, with the same `version` guard; the old chunks stay live | BR-R6 |
| Embeddings paused at the 70% cap (MM7) | The gateway's "paused" answer is **not an error**: no retry, no dead letter. `merchant-embed` and `doc-ingest` mark the message as handled, and the hourly catch-up job (section 6.2) finishes the work when quota returns. Merchants to embed are found from the data itself (non-empty keys in `transactions` with no `merchant_embeddings` row), so nothing can be forgotten. An empty `merchant_key` means "unknown merchant" and is never matched, cached or embedded (MM4) | MM7, BR-R4 |
| Coach messages (BR-G3, BR-G4, BR-G12) | (0) The api makes both message IDs with Python's `uuid.uuid7()`, the user's first, so ordering by `id` stays right; the assistant ID is also the LangSmith run ID for feedback (ARCHITECTURE §10.5). (1) Before the graph starts, one short transaction checks the thread (row below) and inserts the **user** row. (2) At the end, the **assistant** row is inserted with the guard-approved text. (3) On disconnect, timeout or error, a shielded clean-up step inserts the assistant row with the sentences already shown plus "Reply stopped", so every question has an answer row. A `23503` there means the account was just deleted: drop the row | `ai.chat_messages` is what the user sees; checkpoints are only the agent's memory |
| Agent memory after a stopped reply | LangGraph also saves the state of a cancelled run, which can end with a tool call that has no result, and the next message would then fail. The graph's first step therefore removes AI messages whose tool calls have no matching `ToolMessage` | [INVALID_CHAT_HISTORY](https://docs.langchain.com/oss/python/langgraph/errors/INVALID_CHAT_HISTORY) |
| Saved notes (BR-G11) | Saved by `api` as `mc_app` after the user's click: if the same note exists, return it; else count the user's notes (20 → 409), then `INSERT … ON CONFLICT (user_id, lower(content)) DO NOTHING`. Read once per reply, oldest first. `mc_mcp` gets no grant on this table, because `propose_memory` only checks text. Two clicks at the same moment could leave 21 notes, which is harmless | ADR-0011, D3 |
| Long chats (BR-G8) | Older messages are replaced in the agent's memory by a `summary` value in the LangGraph state. No table changes: it is stored in the checkpoint tables and deleted with them. `ai.chat_messages` is never shortened | ARCHITECTURE §10.2 |
| Thread ownership before memory (re-review M1) | The LangGraph checkpoint tables have no RLS, so **every** checkpointer call for a thread ID taken from a request (load, resume, delete) first runs a short, committed `SELECT 1 FROM ai.chat_threads WHERE id = CAST(:id AS uuid) AND deleted_at IS NULL` under RLS (no row lock held during the turn: no external call inside a transaction, §6.3); 0 rows → 404 and the checkpointer is never called. A deleted thread therefore returns 404 at once, and no new reply can start in it | [row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) |
| Reply deadline (choice E) | Every coach reply runs under a hard `asyncio.timeout(120)`; on expiry the turn is cancelled and the user sees a retry message. So no reply can still be writing checkpoints 5 minutes after it started | ARCHITECTURE §10 |
| Deleting one thread (choice E, replaces fix 15's immediate delete) | `UPDATE ai.chat_threads SET deleted_at = now(), row_version = row_version + 1 WHERE id = CAST(:id AS uuid) AND deleted_at IS NULL` under RLS: the thread disappears at once. The `mc_jobs` purge (section 6.2) later calls `adelete_thread()` and deletes the row (messages cascade). A reply still running when the user clicked Delete has ended long before the purge, so none of its checkpoints can be left behind | BR-G4 |
| MM5 bump must hit one row | The repository asserts `rowcount == 1` on the `data_versions` update; 0 means a missing row, which would leave a stale cache key, so it raises | MM5 |

---

## 9. Money and rounding (D7)
```python
MINOR_UNITS = {"INR": 2, "USD": 2, "EUR": 2, "GBP": 2, "SGD": 2, "AUD": 2, "CAD": 2, "JPY": 0}   # ISO 4217

def to_base(amount: Decimal, rate: Decimal, base_currency: str) -> Decimal:
    exp = Decimal(1).scaleb(-MINOR_UNITS[base_currency])          # 0.01, or 1 for JPY (fix 10)
    return (amount * rate).quantize(exp, rounding=ROUND_HALF_UP)
```
- **One converter:** this is the only code that computes `base_amount`.
- **Same currency:** when `original_currency` equals the base currency, the row stores `fx_rate = 1` and `fx_rate_date = txn_date`, which satisfies `transactions_conversion_chk` for posted rows.
- **Matches the SQL:** amounts are always positive, so `ROUND_HALF_UP` equals PostgreSQL's ties-away-from-zero `round()` used for display totals.
- **Sums only:** SQL sums stored values and never re-rounds them.
- **Validation:** amounts are checked against each currency's minor units (a JPY amount with decimals → 422).
- **Savings rate:** shown to 1 decimal place (MM2).

---

## 10. Data lifecycle and retention
| Data | Kept | Removed by | PRD |
|---|---|---|---|
| Published outbox rows | 7 days | `mc_jobs` | MM5a |
| `processed_messages` | 7 days | `mc_jobs` | ARCHITECTURE §6 |
| `dead_letters` | 7 days (Kafka DLQ ≤ 7 days) | `mc_jobs` | BR-S4 |
| Uploaded CSV **and its error report** | 30 days after the job finishes | `mc_jobs` | BR-I12 |
| Export files | 24 hours | `mc_jobs` | BR-E3 |
| Expired refresh tokens | 1 day after expiry | `mc_jobs` (daily) | BR-A3 |
| User account | until deletion, then the flow below | `mc_app` + `mc_jobs` retries | BR-S2–S4 |
| `llm_usage`, `guardrail_events`, `audit_log` | kept, anonymised | `ON DELETE SET NULL` | BR-S3 |
| Deleted chat threads, their messages and checkpoints | 5 minutes after the user deletes them (after any running reply has ended) | `mc_jobs` purge | BR-G4 (choice E) |
| Saved notes (`ai.user_memories`) | until the user deletes them or the account | `mc_app`; FK cascade | BR-G11 |
| Deleted-user tombstone | permanently (IDs only) | — | BR-S4 |

**Account deletion** runs in one transaction as `mc_app`, with `app.user_id` set:
0. `SELECT 1 FROM auth.users WHERE id = (SELECT app.current_user_id()) FOR UPDATE`. This blocks a new thread from committing meanwhile: its foreign-key check takes `FOR KEY SHARE` on the user row, which conflicts with `FOR UPDATE` ([explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html#LOCKING-ROWS)), so no thread can escape the clean-up list. This lock can deadlock with a concurrent sample-data load (which locks `data_versions`, then its inserts check the user row); PostgreSQL detects it (`40P01`), and the request retries once.
1. Read the thread IDs.
2. Clear `ops.audit_log.target_id`.
3. Clear `ops.dead_letters.msg_key`.
4. Insert `auth.deleted_users` with `pending_thread_ids`.
5. `DELETE FROM auth.users` (allowed by `users_delete_self`). The cascades and SET NULLs follow.

Storage and Redis are cleaned after commit, with retries (ARCHITECTURE §11). Checkpoints for `pending_thread_ids` are deleted by `mc_jobs` once the tombstone is older than 5 minutes (choice E).

---

## 11. Migrations (Alembic)
- **Bootstrap first (section 3.1):** roles, the database and the extension, created once as the superuser. **Migration 0001** creates schemas (except `ext` and `ops`), grants, tables, indexes, policies and functions, as `mc_owner`.
- **Multi-schema:** `include_schemas=True`; the version table is `ops.alembic_version` (hidden from runtime roles). Schema `ops` comes from bootstrap, because Alembic creates its version table before running any migration ([Alembic `MigrationContext.run_migrations`](https://github.com/sqlalchemy/alembic/blob/main/alembic/runtime/migration.py)); 0001's downgrade never drops `ops`, but it does drop the four tables it created there (`outbox`, `processed_messages`, `dead_letters`, `audit_log`), otherwise the next `upgrade` would fail with "already exists".
- **Changing definer functions later:** `CREATE OR REPLACE`/`DROP` work as `mc_owner`, which inherits `mc_definer`'s owner rights (bootstrap `INHERIT TRUE`).
- **Constraint names:** SQLAlchemy `naming_convention` keeps them stable.
- **Safe migration rules:**
  - `SET LOCAL lock_timeout = '5s'`
  - `CREATE INDEX CONCURRENTLY` in an `autocommit_block()`
  - a new `NOT NULL`/`CHECK` on a populated table goes in as `NOT VALID`, then `VALIDATE`
  - idempotent constraint adds use a `DO $$ … pg_constraint … $$` block (`ADD CONSTRAINT IF NOT EXISTS` is not valid PostgreSQL)
  - expand → migrate → contract for renames, drops and type changes: (1) add the new column or table, (2) release code that works with both, (3) copy the data in batches, (4) remove the old part in a **later** release. Phase 1 runs on one laptop, where a short stop is fine. In Phase 2, Azure Container Apps can run an old and a new revision side by side (traffic splitting between revisions, [ingress](https://learn.microsoft.com/en-us/azure/container-apps/ingress-overview)), so both versions must work with the same database
- **Adding columns to populated tables:**
  - A constant default or `now()` is fast.
  - A volatile default (`uuidv7()`, `clock_timestamp()`), a stored generated column, an identity column or a constrained domain **rewrites the table** ([ALTER TABLE](https://www.postgresql.org/docs/current/sql-altertable.html); correction 3). Add those nullable, backfill in batches, then tighten.
- **Generated columns:** always `STORED`, because PG18+ defaults to `VIRTUAL` (correction 5).
- **Backfills** run as `mc_owner`, which has `BYPASSRLS`. Otherwise `FORCE`d RLS would make them change 0 rows (fix 3).
- **LangGraph `setup()`:** runs after Alembic on an autocommit connection, followed by the checkpoint grants (section 4.3).
- **Seeds** run with `app.role`/`app.user_id` set (fix 13), with fixed UUIDs and dates for deterministic evals.

---

## 12. Scale and the partition path (D6)
| Item | Phase 1 | At ~100k users (estimate, ARCHITECTURE §12) |
|---|---|---|
| `money.transactions` rows | a few thousand | ~6M/month, ~72M/year |
| Size | MBs | ~36 GB/year at an assumed ~0.5 KB/row with indexes (**estimate**; measure on the seed) |
| Partitioning | none | monthly `RANGE (txn_date)` near ~100M rows |

**Partition path:**
- **Create:** a new partitioned table with `PRIMARY KEY (id, txn_date)` (unique keys must include the partition key; foreign keys on partitioned tables work since PG11: correction 1).
- **Copy:** in batches.
- **Swap and retire:** swap the table names, and drop old data one partition at a time.
- **Why it's cheap:** no table has a foreign key **to** `money.transactions`.

**Other levers, in order:**
1. A covering index for the dashboard: `(user_id, txn_date) INCLUDE (category_id, type, status, base_amount)`.
2. PgBouncer (Phase 2), for the pooled connections only; the advisory-lock connections stay direct (section 6.3).
3. A read replica for base-currency dashboard totals only. Read `data_versions.version` on the replica first; if it is lower than on the main database, use the main database, or an old total would be cached under the new version (ARCHITECTURE §12.5).
4. BRIN on `created_at` for very large logs.
5. Merchant vector search: if one user passes ~10k merchants, add an index strategy then (measure first).

**Backups:** none in Phase 1 (synthetic data; the seeder rebuilds it). Phase 2 uses Azure's automatic backups with point-in-time restore, plus one restore test (ARCHITECTURE §12.5). A manual `pg_dump` must run as `mc_owner`: pg_dump turns row security off and fails for a role that can't bypass it ([pg_dump](https://www.postgresql.org/docs/current/app-pgdump.html)).

**Sharding (written plan only, not built).** Partitioning splits one table inside one server. Sharding splits the data over several servers. It comes last, after every lever above and a bigger server, because it makes the points below harder.
- **Split key:** `user_id`. Every user-owned table already has it, parent and child rows carry the same one (D1), and almost every query is for one user. One user's data therefore stays together on one server, and the cross-table transactions keep working.
- **What would have to change:**
  - Primary keys on `id` alone would become `(user_id, id)` if the sharding tool needs the split key in every unique key, as PostgreSQL partitioning does.
  - Sign-in looks users up by email, and refresh by token hash, before the user is known. Both need a small central lookup table.
  - Shared tables (`fx_rates`, `knowledge_docs`, `doc_chunks`, the default templates) need a copy on every server.
  - Each server needs its own outbox relay.
  - Admin pages that cover all users must ask every server and add up the answers.
- **When:** only when one server can't keep up with the writes. The estimate above (~72M rows a year) is handled by monthly partitions first.

---

## 13. Testing the database
| Test | Proves |
|---|---|
| RLS isolation: user A, with **no** `WHERE`, sees 0 of user B's rows in each of the 18 tables; unset `app.user_id` → 0 rows; `set_config` outside a transaction → 0 rows | D2 fails closed (fix 18) |
| CI catalog check: every table in `auth`/`money`/`ai` outside the global list has ENABLE + FORCE **and at least one policy** | fix 12, re-review H3 |
| Thread ownership: user A asking to load or delete user B's thread gets 404, and B's checkpoints are untouched | re-review M1 |
| Delete a thread while a reply is streaming: it disappears at once; after the purge, 0 checkpoint rows remain for it | choice E |
| Composite FK: a transaction with another user's `category_id` → FK error | D1 |
| Roles: `mc_mcp` cannot read `password_hash` or delete transactions; `mc_app` cannot create tables; a user cannot set their own `role` or `is_active` (trigger raises `42501`) | D3, fix 11 |
| `CHECK`s: bad type, non-positive amount, posted row without `base_amount`, budget not on the 1st, threshold 90 → rejected | D4 |
| Optimistic lock: two updates with the same `row_version` → the second returns 0 rows and 412; the same request for another user's ID or a deleted ID → 404 | D8 |
| `mc_mcp` runs `set_budget` end to end through SQLAlchemy, including the outbox insert | section 6.1 grants |
| Replace a knowledge document: the old version is found by search while the new one is `indexing`, and still found after it ends `failed`; an older `version` event changes nothing | BR-R6 |
| Embedding cap reached: no dead letter is written; after the reset the catch-up job fills every missing merchant | MM7 |
| Stop a reply during a tool call, then send another message in the same thread: it is answered, and both questions have an answer row | BR-G3, BR-G4 |
| Rounding: `to_base` table tests including ties, JPY (0 decimals) and INR | D7, fix 10 |
| Missing FK indexes: catalog query fails CI if any FK lacks a leading index | design-postgres-tables |
| List paging (LR1–LR3): for each paged list, 50 rows → pages of 20, 20, 10 and then `next_cursor = null`; a row inserted between pages → no duplicate and no skipped row; under RLS the keyset query uses its index (`EXPLAIN`) | PRD LR1–LR3 |
| Migrations: bootstrap → `upgrade head` → `downgrade base` → `upgrade head` on a fresh `pgvector/pgvector:1.0.0-pg18`, **without** LangGraph `setup()` (its tables live in `ai` outside Alembic; drop them first if present) | reversible migrations |
| Delete account: afterwards no row references the user except the documented anonymised / tombstone / outbox rows. **Run as a `BYPASSRLS` role** (for example `mc_owner`). A role under RLS would see 0 rows and pass without checking anything | BR-S2–S4, fix 22 |

---

## 14. Traceability (PRD → database)
| PRD | Tables / constraints |
|---|---|
| F2, BR-A1–A9 | `auth.users` (unique lower(email), role guard trigger), `auth.refresh_tokens`, `auth_api.*` |
| F3, BR-S1–S5 | `users.base_currency` + onboarding check, `users.timezone`, `auth.deleted_users`, SET NULL FKs, deletion flow |
| F4, BR-T1–T10 | `money.templates`, `money.categories` (groups, system kinds, archive, merge, active-name uniqueness, in-use rule) |
| F5, BR-C1–C10, MM6 | `money.transactions` conversion check, `money.fx_rates`, `money.deleted_fingerprints` |
| F6, BR-L1–L5 | `transactions_cursor_idx`, `description_tsv` (per-user filter, no GIN), `money.user_rules` |
| LR1–LR4 (list paging and order) | Keyset paging on `(time, id)` (section 7): `import_jobs_user_created_idx`, `export_jobs_user_created_idx`, `notifications_user_created_idx`, `chat_threads_user_updated_idx`, `users_created_idx`, `eval_runs_created_idx`, `dead_letters_created_idx`; daily usage grouped from `llm_usage_created_idx`; categories by `grp`, `sort_order`, `id` (no index: a few dozen rows per user); memories sorted in memory (at most 20); chat messages 20 per load on `chat_messages_thread_idx`; usage days in UTC; templates and guides A to Z, not paged (no index) |
| F7, BR-I1–I14, MM4, MM5a | `money.import_jobs`, `fingerprint`, `merchant_key`, `money.merchant_category_cache`, `ops.outbox`, `ops.processed_messages`, `ops.dead_letters` |
| F8, BR-E1–E5 | `money.export_jobs` |
| F9, BR-D1–D5, MM2, MM5 | dashboard query, `money.data_versions` |
| F10, BR-B1–B7 | `money.budgets`, `money.alerts`, `money.notifications` |
| F11, BR-R1–R6 | `ai.knowledge_docs` (`source_key`, status), `ai.doc_chunks`, `ai.merchant_embeddings` (exact per-user search) |
| F12, BR-G1–G11 | `ai.chat_threads`, `ai.chat_messages`, `ai.user_memories`, LangGraph checkpoints in `ai` |
| F13, BR-M1–M4 | `mc_mcp` grants (column-limited), RLS |
| F14, BR-SG5 | `ai.guardrail_events` |
| F15, BR-V1–V2 | `ai.eval_runs`, fixed-UUID seeds |
| F16, BR-AD1–AD2 | `admin_api.user_overview()`, `ops.audit_log` |
| F18, MM7 | `ai.llm_usage` (`model_family`) |

---

## 15. Skill compliance check: `design-postgres-tables`
| Skill rule | Result |
|---|---|
| Primary keys; `BIGINT IDENTITY` unless opacity/global uniqueness is needed | ✅ `uuidv7()` for exposed IDs (the skill's opaque-ID exception, PG18+); `bigint` identity for logs |
| 3NF; denormalise only with a reason | ✅ Three documented copies: `merchant_key` (MM4), `base_amount` (BR-C1), `category_name_snapshot` (BR-T8) |
| `NOT NULL` where required; defaults | ✅ |
| Index FK columns manually | ✅ All 33 FKs have leading indexes (32 in the second independent review, plus `user_memories`) |
| Types: `text`, `timestamptz`, `numeric`, identity; never `varchar`/`char`/`serial`/`money`/`timetz`/precision | ✅ |
| `BOOLEAN NOT NULL` | ✅ |
| Integers | ✅ `bigint` for counters that can grow, `integer` for bounded ones, `smallint` only with `CHECK` |
| UNIQUE + NULLs | ✅ Only `templates (user_id, id)` is nullable, intentionally `NULLS DISTINCT` |
| `CHECK` + `NOT NULL` | ✅ |
| Text search: config in columns **and** queries | ✅ `'simple'` / `'english'` |
| JSONB with `jsonb_typeof` | ✅ |
| Upserts on exact unique indexes | ✅ (partial-index path → 23505 → 409) |
| Update-heavy rows: separate hot/cold columns, fillfactor, unindexed hot columns | ✅ hot counter split into `money.data_versions` (choice B) with `fillfactor = 90`; `version` is not indexed, so updates stay HOT |
| Insert-heavy: few indexes, batching | ✅ (no index that RLS makes unusable: choices C and D) |
| Partitioning > ~100M, unique keys include the partition key | ✅ D6 |
| Generated columns `STORED` when indexed | ✅ |
| RLS | ✅ ENABLE + FORCE on all 18, policies, CI check |
| Safe schema evolution | ✅ section 11 (with corrections) |

---

## 16. Sources (read 2026-12-15)
- **Skills:**
  - Timescale/TigerData `design-postgres-tables` (Apache-2.0): https://github.com/timescale/pg-aiguide/blob/main/skills/design-postgres-tables/SKILL.md (installed locally with corrections)
  - Supabase `supabase-postgres-best-practices` v1.1.1: https://github.com/supabase/agent-skills/tree/main/skills/supabase-postgres-best-practices
  - Anthropic `system-design`: https://github.com/anthropics/knowledge-work-plugins/blob/main/engineering/skills/system-design/SKILL.md
  - Anthropic `sql-queries`: https://github.com/anthropics/knowledge-work-plugins/blob/main/data/skills/sql-queries/SKILL.md
- **PostgreSQL docs:**
  - schemas: https://www.postgresql.org/docs/current/ddl-schemas.html
  - constraints: https://www.postgresql.org/docs/current/ddl-constraints.html
  - partitioning: https://www.postgresql.org/docs/current/ddl-partitioning.html
  - ALTER TYPE: https://www.postgresql.org/docs/current/sql-altertype.html
  - math functions: https://www.postgresql.org/docs/current/functions-math.html
  - text search in tables: https://www.postgresql.org/docs/current/textsearch-tables.html
  - row security: https://www.postgresql.org/docs/current/ddl-rowsecurity.html
  - CREATE POLICY: https://www.postgresql.org/docs/current/sql-createpolicy.html
  - CREATE ROLE: https://www.postgresql.org/docs/current/sql-createrole.html
  - ALTER FUNCTION: https://www.postgresql.org/docs/current/sql-alterfunction.html
  - UPDATE: https://www.postgresql.org/docs/current/sql-update.html
  - ALTER TABLE: https://www.postgresql.org/docs/current/sql-altertable.html
  - PostgreSQL 18 release notes: https://www.postgresql.org/docs/18/release-18.html
- **pgvector:**
  - README: https://github.com/pgvector/pgvector
  - CHANGELOG: https://github.com/pgvector/pgvector/blob/master/CHANGELOG.md
  - `vector.control`: https://raw.githubusercontent.com/pgvector/pgvector/master/vector.control
- **RLS and non-leakproof operators** (pgsql mailing list):
  - https://www.postgresql.org/message-id/2692148.1748637435%40sss.pgh.pa.us
  - https://www.postgresql.org/message-id/14241.1565725716@sss.pgh.pa.us
- **LangGraph checkpoint-postgres:** https://github.com/langchain-ai/langgraph/blob/main/libs/checkpoint-postgres/langgraph/checkpoint/postgres/base.py
- **Python decimal:** https://docs.python.org/3/library/decimal.html
- **RFC 9110:** https://www.rfc-editor.org/rfc/rfc9110

---

## 17. Review log
- **v1.0 self-check (2026-12-15):** fixed three of my own bugs:
  - no DELETE policy on `auth.users`
  - definer functions filtered by `FORCE`d RLS
  - `row_number()` over all rows defeating HNSW
- **Independent principal-level review (2026-12-15):** NO-GO with 6 must-fix and 18 minor items. **22 applied in v1.1:**
  1. bootstrap script for the superuser-only steps
  2. definer ownership transfer
  3. `mc_owner` BYPASSRLS for backfills
  4. `mc_jobs` column grants
  5. `mc_jobs` LangGraph connection and grants
  6. `mc_readonly` in policies
  7. lock-free outbox relay on a dedicated connection
  8. late writes for deleted users
  9. category cascade and "in use" rule
  10. edit recomputes conversion + minor-unit rounding
  11. self-promotion guard + column-limited MCP grants
  12. ENABLE/FORCE on all user-owned tables + CI check
  13. admin seeds set `app.role`
  14. `knowledge_docs.source_key`/`failure_reason` + ready-only search
  15. retention for refresh tokens, error reports and thread checkpoints
  16. chat order by `id`
  17. grant hygiene
  18. parameter casts + the autocommit test
  19. guarded rate retry
  20. architecture/PRD sync
  21. citations corrected (optimistic locking cites RFC 9110 only; the unsourced Supabase-definer line was removed)
  22. delete-account and FORCE tests run as a `BYPASSRLS` role

  **The remaining 2 review items became choices C and D, both decided (section 18).**
- **Second independent review of v1.1 (2026-12-15):** NO-GO with 3 high, 1 medium and 9 low items, all with one clear fix and none reopening D1–D9 or A–D. **All 13 applied in v1.2:**
  - H1 schema `ops` moved to bootstrap (Alembic writes its version table before 0001 runs)
  - H2 `EXECUTE` grants before the ownership transfer, one transfer window, `INHERIT TRUE` membership
  - H3 a policy for `ai.chat_messages`, the 15 owner-policy tables listed by name, CI fails any RLS table without a policy
  - M1 RLS-checked thread lookup before any checkpointer call
  - L1 bootstrap via a `.sh` init script; L2 `mc_owner` search path; L3 `set_config` before late writes; L4 sign-up ID made in the app; L5 assert the version bump hits one row; L6 same-currency rate = 1; L7 lock the user row first in account deletion; L8 doc title in search results; L9 counts and wording
- **Third, targeted check of v1.2 (2026-12-15):** all 13 fixes confirmed correct; counts confirmed (17 RLS tables, 15 owner-policy tables, 32 FKs all indexed, 13 connections); migration-0001 statement order confirmed. It found 1 medium issue: my thread-ownership `FOR UPDATE` claim was wrong, and a reply still running after a thread delete could leave orphan checkpoints → **choice E** (decided: soft delete + reply deadline + delayed purge). Its 5 low notes were applied: schema list in §11, `mc_owner` ownership wording, category merge counts as "in use", deadlock retry in account deletion, `downgrade base` test without LangGraph tables
- **Pre-build gap review, `GAPS.md` (2026-12-16):** each item was checked against these documents and official sources before any change. Applied here in v1.3:
  - 404 vs 412 after a conditional update (H1)
  - document replacement without a search outage; the `status = 'ready'` search filter from fix 14 is replaced by the atomic chunk swap (H5)
  - `dead_letters.consumer_group` and the embedding catch-up job (M1)
  - coach message persistence and agent-memory repair (M6)
  - category-group check listed as a service rule (M4)
  - sign-up no longer creates the template, stable custom-field keys, `ops` tables in the downgrade, `SELECT (id)` for `mc_mcp` (section 4 items 1, 4, 5, 6)

  Not changed, because the evidence showed no gap: M2 and M7. Reasons are in `GAPS.md` section 6.
- **v1.4 (2026-12-17):** reranking needs 20 search results instead of 5 (section 7), and chat summaries live in the existing checkpoint tables (section 8). No table, role or grant changed.
- **v1.5 (2026-12-17):** one new table, `ai.user_memories`, for memory across chats (BR-G11, owner's choice). It follows the existing rules: owner policy, FORCE RLS, cascade on account deletion, indexed foreign key. Nothing else in the schema changed. Now 29 own tables, 18 under RLS, 33 foreign keys.
- **v1.6 (2026-12-17):** final pre-build review. Category locks, guarded re-categorise, fingerprint rules for corrected entries, checks before the database limits, role settings placed in bootstrap (sections 3, 6, 7, 8). No table, column, policy or grant changed.
- **v1.13 (2026-12-23):** engine moved from PostgreSQL 19.0 to **18.7** (ADR-0005 amendment, owner's choice for Azure parity). Nothing in this design needs 19: `uuidv7()` and every other feature used here exist in 18. No table, column, policy or grant changed. Checked on 18.7: bootstrap and the 0001 round-trip.
- **v1.12 (2026-12-23):** notes only, for the doc decisions the owner settled that day (PRD v1.13, ARCHITECTURE v1.12). No new table, column, check or index. `GET /me`'s `has_transactions` (PRD BR-D5) is one `EXISTS` query that uses the existing `transactions_cursor_idx`, which starts with `user_id`. Notes on `templates.kind` (a copy keeps its kind; blank = `custom`) and `eval_runs.mode` (recorded runs are saved too). The name limits that PRD BR-T13 and BR-G4 now state (template 1–80, category 1–60, chat title 1–120) were already checks here.
- **v1.11 (2026-12-21):** UX review fixes, each decided by the owner (PRD v1.11). One new check, `knowledge_docs_title_chk` (title 1–120 characters). Notes only for the rest: archive ends the budget and restore rules (section 4.2), custom-field limits, the per-metric `eval_runs.scores` shape, chat titles from the first message, and the S19 job-ID search. No table, index, policy or grant changed.
- **v1.10 (2026-12-21):** list paging and order (PRD LR1–LR4, each decided by the owner). Seven list indexes end with `id` now, so each list can page on `(time, id)`; one of them is new, `users_created_idx`. Keyset queries are added in section 7 (the BR-L1 query now reads 51 rows to tell the last page) and a paging test in section 13. No table, column, policy or grant changed. Settled the same day by the owner: a usage "day" is a UTC day (PRD LR2a), chat messages load 20 at a time on the existing `chat_messages_thread_idx`, and templates and guides are listed A to Z without paging (no new index).
- **v1.9 (2026-12-18):** a PgBouncer rule found in review (section 6.3). No table, column, policy or grant changed.
- **v1.8 (2026-12-18):** notes only: the expand → migrate → contract rule now covers drops and type changes (section 11), Phase 2 backups (section 12), and app-made message IDs for feedback (section 8). No table, column, policy or grant changed.
- **v1.7 (2026-12-17):** Phase 2 notes only (section 12): a version check for the read replica and a written sharding plan. No table, column, policy or grant changed.

## 18. Design choices (asked one at a time, all decided 2026-12-15)
| # | Choice | Priority | Outcome |
|---|---|---|---|
| A | Privileged roles | High | **Decided 2026-12-15: three roles** (`mc_owner` BYPASSRLS, `mc_jobs`, `mc_definer`) |
| B | Hot `data_version` counter | Medium | **Decided 2026-12-15: own narrow table `money.data_versions`** |
| C | Merchant search | Medium | **Decided 2026-12-15: exact per-user search, no HNSW on `merchant_embeddings`** |
| E | Thread delete while a reply is still being written (third review C1) | Medium | **Decided 2026-12-15: soft delete + 120 s reply deadline + purge after 5 min** |
| D | Transaction text-search GIN index | Medium | **Decided 2026-12-15: dropped; the STORED `description_tsv` column stays** |
