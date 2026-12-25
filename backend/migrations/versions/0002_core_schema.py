"""The whole DB_DESIGN schema: 29 tables, RLS, definer functions and grants (BUILD_PLAN Brick 1.1, Q6).

The SQL lives in migrations/sql/ so it reads like DB_DESIGN sections 4-6, which it copies.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24
"""

from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SQL_DIR = Path(__file__).resolve().parent.parent / "sql"


def _run(file_name: str) -> None:
    # exec_driver_sql skips SQLAlchemy's ":name" parsing; with no parameters psycopg sends the whole
    # file as one simple query, inside Alembic's transaction, so a failure leaves nothing half-made.
    op.get_bind().exec_driver_sql((_SQL_DIR / file_name).read_text(encoding="utf-8"))


def upgrade() -> None:
    _run("0002_core_schema.up.sql")


def downgrade() -> None:
    _run("0002_core_schema.down.sql")
