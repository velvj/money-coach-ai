"""Schemas per domain (DB_DESIGN section 3.2). Every table arrives in 0002, the whole DB_DESIGN schema at once
(BUILD_PLAN Brick 1.1, owner's choice Q6).

Revision ID: 0001
Revises:
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# ops is created by db/bootstrap.sql, because Alembic writes ops.alembic_version before this runs.
SCHEMAS = ["app", "auth", "auth_api", "money", "ai", "admin_api"]


def upgrade() -> None:
    op.execute("CREATE SCHEMA app       AUTHORIZATION mc_owner")  # RLS helper functions
    op.execute("CREATE SCHEMA auth      AUTHORIZATION mc_owner")
    op.execute("CREATE SCHEMA auth_api  AUTHORIZATION mc_owner")  # pre-login SECURITY DEFINER lookups
    op.execute("CREATE SCHEMA money     AUTHORIZATION mc_owner")
    op.execute("CREATE SCHEMA ai        AUTHORIZATION mc_owner")  # also holds LangGraph checkpoint tables
    op.execute("CREATE SCHEMA admin_api AUTHORIZATION mc_owner")  # admin count functions
    # functions start closed to everyone (grant hygiene)
    op.execute("ALTER DEFAULT PRIVILEGES FOR ROLE mc_owner REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC")


def downgrade() -> None:
    op.execute("ALTER DEFAULT PRIVILEGES FOR ROLE mc_owner GRANT EXECUTE ON FUNCTIONS TO PUBLIC")
    for schema in reversed(SCHEMAS):
        op.execute(f"DROP SCHEMA {schema}")
