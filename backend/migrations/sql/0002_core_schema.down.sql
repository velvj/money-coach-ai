-- Reverses 0002_core_schema.up.sql. Runs as mc_owner, which inherits mc_definer's owner rights (bootstrap INHERIT TRUE).
-- LangGraph checkpoint tables (brick 4.4) live in ai outside Alembic: drop them first if present (DB_DESIGN 13).
ALTER DEFAULT PRIVILEGES FOR ROLE mc_owner IN SCHEMA auth, money, ai, ops
  REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM mc_app;
ALTER DEFAULT PRIVILEGES FOR ROLE mc_owner IN SCHEMA auth, money, ai, ops
  REVOKE SELECT ON TABLES FROM mc_readonly;

DROP FUNCTION admin_api.user_overview();
DROP FUNCTION auth_api.refresh_lookup(bytea);
DROP FUNCTION auth_api.login_lookup(text);

-- Reverse FK order; DROP TABLE also removes each table's indexes, policies, triggers and grants
DROP TABLE ops.audit_log, ops.dead_letters, ops.processed_messages, ops.outbox;
DROP TABLE ai.guardrail_events, ai.llm_usage, ai.eval_runs, ai.merchant_embeddings, ai.doc_chunks,
           ai.knowledge_docs, ai.user_memories, ai.chat_messages, ai.chat_threads;
DROP TABLE money.notifications, money.alerts, money.budgets, money.fx_rates, money.merchant_category_cache,
           money.user_rules, money.deleted_fingerprints, money.transactions, money.export_jobs,
           money.import_jobs, money.categories, money.templates, money.data_versions;
DROP TABLE auth.deleted_users, auth.refresh_tokens, auth.users;

DROP FUNCTION app.users_guard();
DROP FUNCTION app.is_admin();
DROP FUNCTION app.current_user_id();

-- ops comes from bootstrap and outlives 0001's downgrade, so its schema grant is revoked here
REVOKE USAGE ON SCHEMA ops FROM mc_app, mc_mcp, mc_jobs, mc_readonly;
