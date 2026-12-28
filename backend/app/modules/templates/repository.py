"""SQL for templates and categories (DB_DESIGN 4.2). Runs as the user, under RLS: anyone may read the
defaults, only an admin session may write them."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.templates.models import Category, Template
from app.modules.templates.schemas import DefaultTemplate


@dataclass(frozen=True, slots=True)
class DefaultRow:
    kind: str
    name: str
    fields: list[dict[str, Any]]
    categories: list[dict[str, Any]]


async def insert_default(session: AsyncSession, template: DefaultTemplate) -> bool:
    """False if this default already exists: it is left as it is, because an admin may have edited it."""
    data = template.model_dump(mode="json")
    added = await session.scalar(
        pg_insert(Template)
        .values(
            id=template.id,
            kind=template.kind,
            name=template.name,
            fields=data["fields"],
            default_categories=data["categories"],
        )
        .on_conflict_do_nothing(index_elements=[Template.id])
        .returning(Template.id)
    )
    return added is not None


async def read_default(session: AsyncSession, template_id: uuid.UUID) -> DefaultRow | None:
    """A default a new user may choose: not retired, and never another person's own template."""
    row = (
        await session.execute(
            select(Template.kind, Template.name, Template.fields, Template.default_categories).where(
                Template.id == template_id, Template.user_id.is_(None), Template.retired_at.is_(None)
            )
        )
    ).first()
    return DefaultRow(row[0], row[1], row[2], row[3] or []) if row else None


async def insert_template(
    session: AsyncSession, template_id: uuid.UUID, user_id: uuid.UUID, source: DefaultRow
) -> None:
    await session.execute(
        insert(Template).values(
            id=template_id, user_id=user_id, kind=source.kind, name=source.name, fields=source.fields
        )
    )


async def insert_categories(session: AsyncSession, rows: Sequence[dict[str, Any]]) -> None:
    await session.execute(insert(Category), rows)
