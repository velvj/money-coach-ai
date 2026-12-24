-- Migration 0002: the whole DB_DESIGN schema (BUILD_PLAN brick 1.1, owner's choice Q6).
-- Copied from docs/DB_DESIGN.md sections 4, 5 and 6. Runs as mc_owner. Section numbers point to the design.
-- If this file and DB_DESIGN.md ever differ, DB_DESIGN.md is the source of truth: fix this file.

-- ===================================================================================================
-- 5.1 RLS helper functions (needed by the users_guard trigger and every policy)
-- ===================================================================================================
-- NULLIF: after an earlier transaction-local setting ends, current_setting(…, true) returns '' in the same session
CREATE FUNCTION app.current_user_id() RETURNS uuid LANGUAGE sql STABLE
  AS $$ SELECT NULLIF(current_setting('app.user_id', true), '')::uuid $$;
CREATE FUNCTION app.is_admin() RETURNS boolean LANGUAGE sql STABLE
  AS $$ SELECT coalesce(current_setting('app.role', true), '') = 'admin' $$;

-- ===================================================================================================
-- 4.1 auth
-- ===================================================================================================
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

-- ===================================================================================================
-- 4.2 money
-- ===================================================================================================
-- MM5 cache-key counter, split out of auth.users (choice B). Bumped last in every money write.
CREATE TABLE money.data_versions (
  user_id    uuid PRIMARY KEY REFERENCES auth.users (id) ON DELETE CASCADE,
  version    bigint NOT NULL DEFAULT 0 CONSTRAINT data_versions_version_chk CHECK (version >= 0),
  updated_at timestamptz NOT NULL DEFAULT now()
) WITH (fillfactor = 90);   -- room on each page for HOT updates

CREATE TABLE money.templates (
  id                 uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id            uuid REFERENCES auth.users (id) ON DELETE CASCADE,   -- NULL = admin default (BR-T1)
  kind               text NOT NULL CONSTRAINT templates_kind_chk CHECK (kind IN ('salaried','student','freelancer','custom')),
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
-- No GIN index on description_tsv (choice D): under RLS the planner won't use it.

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

-- ===================================================================================================
-- 4.3 ai (LangGraph checkpoint tables come later from AsyncPostgresSaver.setup(), brick 4.4)
-- ===================================================================================================
CREATE TABLE ai.chat_threads (
  id          uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id     uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  title       text NOT NULL DEFAULT 'New chat' CHECK (length(title) BETWEEN 1 AND 120),   -- PRD BR-G4
  row_version integer NOT NULL DEFAULT 1,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  deleted_at  timestamptz,                         -- soft delete; purged after 5 min (choice E)
  CONSTRAINT chat_threads_user_id_id_key UNIQUE (user_id, id)
);
CREATE INDEX chat_threads_user_updated_idx ON ai.chat_threads (user_id, updated_at DESC, id DESC) WHERE deleted_at IS NULL;   -- LR1, LR3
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
CREATE INDEX chat_messages_thread_idx ON ai.chat_messages (user_id, thread_id, id);

CREATE TABLE ai.user_memories (                          -- BR-G11
  id         uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id    uuid NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  content    text NOT NULL CONSTRAINT user_memories_content_chk CHECK (length(btrim(content)) BETWEEN 1 AND 200),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX user_memories_content_key ON ai.user_memories (user_id, lower(content));   -- also indexes the FK

CREATE TABLE ai.knowledge_docs (
  id             uuid PRIMARY KEY DEFAULT uuidv7(),
  slug           text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9-]+$'),   -- made from the title; 409 if taken (PRD F16)
  title          text NOT NULL CONSTRAINT knowledge_docs_title_chk CHECK (length(btrim(title)) BETWEEN 1 AND 120),
  version        integer NOT NULL DEFAULT 1,
  source_key     text NOT NULL,                                   -- docs/{id}/v{version}.md
  content_sha256 bytea NOT NULL CHECK (octet_length(content_sha256) = 32),
  status         text NOT NULL DEFAULT 'indexing'                 -- state of the LATEST upload only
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
-- No vector index (choice C): exact per-user search through the primary key.

CREATE TABLE ai.eval_runs (
  id             uuid PRIMARY KEY DEFAULT uuidv7(),
  mode           text NOT NULL CONSTRAINT eval_runs_mode_chk CHECK (mode IN ('recorded','live')),
  model_id       text NOT NULL,
  prompt_version text NOT NULL,
  git_sha        text NOT NULL,
  scores         jsonb NOT NULL CHECK (jsonb_typeof(scores) = 'object'),   -- {metric: {value, threshold, passed}} (PRD BR-V2)
  passed         boolean NOT NULL,
  experiment_url text,
  created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX eval_runs_created_idx ON ai.eval_runs (created_at DESC, id DESC);   -- S18 paging (LR1, LR3)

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

-- ===================================================================================================
-- 4.4 ops (the schema itself comes from db/bootstrap.sql)
-- ===================================================================================================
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
  consumer_group text NOT NULL,
  msg_key        text,
  user_id        uuid REFERENCES auth.users (id) ON DELETE SET NULL,
  job_id         uuid,   -- S19 exact search scans at most 7 days of rows, so no index (PRD F16)
  ce_type        text NOT NULL,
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

-- ===================================================================================================
-- 5.2 Row-level security: ENABLE + FORCE on all 18 user-owned tables
-- ===================================================================================================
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

-- Standard owner policy on the 16 user-owned tables other than auth.users and money.templates.
-- (SELECT …) makes the helper run once per query, not once per row. No admin exception on money data (BR-AD1).
CREATE POLICY refresh_tokens_owner ON auth.refresh_tokens FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY data_versions_owner ON money.data_versions FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY categories_owner ON money.categories FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY import_jobs_owner ON money.import_jobs FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY export_jobs_owner ON money.export_jobs FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY transactions_owner ON money.transactions FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY deleted_fingerprints_owner ON money.deleted_fingerprints FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY user_rules_owner ON money.user_rules FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY merchant_category_cache_owner ON money.merchant_category_cache FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY budgets_owner ON money.budgets FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY alerts_owner ON money.alerts FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY notifications_owner ON money.notifications FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY chat_threads_owner ON ai.chat_threads FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY chat_messages_owner ON ai.chat_messages FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY user_memories_owner ON ai.user_memories FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));
CREATE POLICY merchant_embeddings_owner ON ai.merchant_embeddings FOR ALL TO mc_app, mc_mcp, mc_readonly
  USING (user_id = (SELECT app.current_user_id())) WITH CHECK (user_id = (SELECT app.current_user_id()));

-- Special cases: auth.users
CREATE POLICY users_self_or_admin ON auth.users FOR SELECT TO mc_app, mc_mcp, mc_readonly
  USING (id = (SELECT app.current_user_id()) OR (SELECT app.is_admin()));
CREATE POLICY users_update ON auth.users FOR UPDATE TO mc_app, mc_mcp
  USING (id = (SELECT app.current_user_id()) OR (SELECT app.is_admin()))
  WITH CHECK (id = (SELECT app.current_user_id()) OR (SELECT app.is_admin()));
CREATE POLICY users_signup ON auth.users FOR INSERT TO mc_app                       -- fix 11: no self-made admins
  WITH CHECK (id = (SELECT app.current_user_id()) AND (role = 'user' OR (SELECT app.is_admin())));
CREATE POLICY users_delete_self ON auth.users FOR DELETE TO mc_app                  -- BR-S2
  USING (id = (SELECT app.current_user_id()));

-- Special cases: money.templates (defaults readable by all; only admins write defaults)
CREATE POLICY templates_read  ON money.templates FOR SELECT TO mc_app, mc_mcp, mc_readonly
  USING (user_id IS NULL OR user_id = (SELECT app.current_user_id()));
CREATE POLICY templates_write ON money.templates FOR ALL TO mc_app
  USING      (user_id = (SELECT app.current_user_id()) OR (user_id IS NULL AND (SELECT app.is_admin())))
  WITH CHECK (user_id = (SELECT app.current_user_id()) OR (user_id IS NULL AND (SELECT app.is_admin())));

-- ===================================================================================================
-- 5.3 + 5.4 SECURITY DEFINER functions (login/refresh lookups before the user is known; admin counts)
-- ===================================================================================================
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

-- ===================================================================================================
-- 5.1 + 6.1 Grants
-- ===================================================================================================
GRANT USAGE ON SCHEMA app TO mc_app, mc_mcp, mc_readonly;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA app TO mc_app, mc_mcp, mc_readonly;   -- policies run these as the caller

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
-- SQLAlchemy adds RETURNING <primary key> to single-row INSERTs, and RETURNING needs SELECT on those columns
GRANT SELECT (id) ON ops.outbox, ai.llm_usage, ai.guardrail_events TO mc_mcp;

-- 6.2 mc_jobs: only what the cross-user schedulers touch (BYPASSRLS, so no policies needed)
-- rate_pending retry (MM6) → MM5 write
GRANT SELECT (id, base_currency, timezone) ON auth.users TO mc_jobs;
GRANT SELECT, UPDATE ON money.data_versions TO mc_jobs;
GRANT SELECT, UPDATE ON money.transactions TO mc_jobs;
GRANT SELECT, INSERT ON money.fx_rates TO mc_jobs;
-- outbox (+ re-queue writes), processed-message and dead-letter clean-up
GRANT SELECT, INSERT, DELETE ON ops.outbox TO mc_jobs;
GRANT SELECT, DELETE ON ops.processed_messages, ops.dead_letters TO mc_jobs;
-- re-queue of stuck jobs, upload + error-report purge (30 d), export expiry (24 h)
GRANT SELECT, UPDATE ON money.import_jobs, money.export_jobs TO mc_jobs;
-- expired refresh tokens (daily, fix 15)
GRANT SELECT, DELETE ON auth.refresh_tokens TO mc_jobs;
-- deleted-account clean-up (checkpoint grants come after LangGraph setup(), brick 4.4)
GRANT SELECT, UPDATE ON auth.deleted_users TO mc_jobs;
-- soft-deleted thread purge (messages go by FK cascade)
GRANT SELECT, DELETE ON ai.chat_threads TO mc_jobs;
-- embedding catch-up (hourly)
GRANT SELECT, INSERT ON ai.merchant_embeddings TO mc_jobs;
GRANT INSERT ON ai.llm_usage TO mc_jobs;
GRANT SELECT (id) ON ai.llm_usage TO mc_jobs;
GRANT SELECT ON ai.knowledge_docs TO mc_jobs;
