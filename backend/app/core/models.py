"""Declarative base for every module's models.py (ARCHITECTURE 4: modules own their tables).

The tables are created by hand-written migrations (migrations/sql/0002_core_schema.up.sql, a copy of
DB_DESIGN 4-6), which are the source of truth for CHECKs, indexes, policies and grants. Models mirror the
columns and keys so the code can query them; tests/db/test_models_match_db.py fails if the two drift apart.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, MetaData, Uuid, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# DB_DESIGN 2: `<table>_<cols>_<key|fkey|chk|idx>`, the same names PostgreSQL and 0002 use (ADR-0012)
NAMING_CONVENTION = {
    "ix": "%(table_name)s_%(column_0_N_name)s_idx",
    "uq": "%(table_name)s_%(column_0_N_name)s_key",
    "ck": "%(table_name)s_%(constraint_name)s_chk",
    "fk": "%(table_name)s_%(column_0_N_name)s_fkey",
    "pk": "%(table_name)s_pkey",
}

TIMESTAMPTZ = DateTime(timezone=True)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def uuid_pk() -> Mapped[uuid.UUID]:
    """Time-ordered key made by the database (ADR-0012 keys)."""
    return mapped_column(Uuid, primary_key=True, server_default=text("uuidv7()"))


def created_at() -> Mapped[datetime]:
    return mapped_column(TIMESTAMPTZ, server_default=func.now())


def updated_at() -> Mapped[datetime]:
    return mapped_column(TIMESTAMPTZ, server_default=func.now())


def row_version() -> Mapped[int]:
    """Optimistic lock counter (ADR-0012 D8), bumped by the conditional UPDATE in each repository."""
    return mapped_column(server_default=text("1"))


def user_fk(*, nullable: bool = False, on_delete: str = "CASCADE", primary_key: bool = False) -> Mapped[Any]:
    """`user_id … REFERENCES auth.users (id)`; PostgreSQL names it `<table>_user_id_fkey`."""
    return mapped_column(
        Uuid, ForeignKey("auth.users.id", ondelete=on_delete), nullable=nullable, primary_key=primary_key
    )
