"""money.templates and money.categories (DB_DESIGN 4.2). RLS: templates_read/write; categories owner."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKeyConstraint, Text, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import TIMESTAMPTZ, Base, created_at, row_version, updated_at, user_fk, uuid_pk


class Template(Base):
    __tablename__ = "templates"
    __table_args__ = {"schema": "money"}

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID | None] = user_fk(nullable=True)  # NULL = admin default (BR-T1)
    kind: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    fields: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    default_categories: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    retired_at: Mapped[datetime | None] = mapped_column(TIMESTAMPTZ)
    row_version: Mapped[int] = row_version()
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        # composite FKs: a category can only point at its own user's template and categories (D1)
        ForeignKeyConstraint(
            ["user_id", "template_id"],
            ["money.templates.user_id", "money.templates.id"],
            name="categories_template_fkey",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "merged_into_id"],
            ["money.categories.user_id", "money.categories.id"],
            name="categories_merged_into_fkey",
        ),
        {"schema": "money"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    template_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(Text)
    grp: Mapped[str] = mapped_column(Text)
    system_kind: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))
    archived_at: Mapped[datetime | None] = mapped_column(TIMESTAMPTZ)
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    row_version: Mapped[int] = row_version()
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
