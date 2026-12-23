#!/bin/sh
# Runs once, on the first start of an empty Postgres volume (docker-entrypoint-initdb.d).
# A .sh file, not .sql, so psql gets the -v password variables (DB_DESIGN section 3.1).
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  -v mc_owner_pw="$MC_OWNER_PW" \
  -v mc_app_pw="$MC_APP_PW" \
  -v mc_mcp_pw="$MC_MCP_PW" \
  -v mc_jobs_pw="$MC_JOBS_PW" \
  -v mc_readonly_pw="$MC_READONLY_PW" \
  -f /bootstrap.sql
