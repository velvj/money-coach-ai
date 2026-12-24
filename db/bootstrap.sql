-- One-time bootstrap as the superuser, outside Alembic (DB_DESIGN section 3.1).
-- psql -v mc_owner_pw=… -v mc_app_pw=… -v mc_mcp_pw=… -v mc_jobs_pw=… -v mc_readonly_pw=…  (as superuser)
-- Locally it runs from db/10-bootstrap.sh in docker-entrypoint-initdb.d; in CI by a psql step.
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

-- Role timeouts (DB_DESIGN 6.3): here, as the superuser, because mc_owner may not change other roles
ALTER ROLE mc_app  SET idle_in_transaction_session_timeout = '30s';
ALTER ROLE mc_app  SET statement_timeout = '10s';
ALTER ROLE mc_app  SET lock_timeout = '3s';
ALTER ROLE mc_mcp  SET statement_timeout = '5s';
ALTER ROLE mc_mcp  SET idle_in_transaction_session_timeout = '30s';
ALTER ROLE mc_jobs SET statement_timeout = '60s';
ALTER ROLE mc_jobs SET idle_in_transaction_session_timeout = '60s';
