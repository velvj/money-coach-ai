"""SQL for transactions (DB_DESIGN 4.2, 7, 8). Runs as the user, under RLS: another user's rows look
as if they don't exist. No rules here, only reading and saving; the rules are in service.py and rules.py.

Editing and deleting use `update_if_version` and `delete_if_version` from core/concurrency.py.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import insert, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.templates.models import Category
from app.modules.transactions.models import DeletedFingerprint, Transaction


@dataclass(frozen=True, slots=True)
class UserSettings:
    base_currency: str
    today: date  # in the user's own time zone (MM3)


async def read_settings(session: AsyncSession, user_id: uuid.UUID) -> UserSettings:
    row = (
        await session.execute(
            text(
                "SELECT base_currency, (now() AT TIME ZONE timezone)::date AS today"
                " FROM auth.users WHERE id = :uid"
            ),
            {"uid": user_id},
        )
    ).one()
    return UserSettings(base_currency=row.base_currency, today=row.today)


async def lock_category(session: AsyncSession, category_id: uuid.UUID) -> Category | None:
    """The category, locked so nobody can archive or merge it before we save (DB_DESIGN 8). A merged category
    leads to the one it was merged into. None if this user has no such category."""
    while True:
        category = await session.scalar(
            select(Category).where(Category.id == category_id).with_for_update(read=True)
        )
        if category is None or category.merged_into_id is None:
            return category
        category_id = category.merged_into_id


async def remember_deleted(session: AsyncSession, user_id: uuid.UUID, fingerprint: bytes) -> None:
    """A later bank statement must not bring a deleted row back (PRD BR-I4 b)."""
    await session.execute(
        pg_insert(DeletedFingerprint)
        .values(user_id=user_id, fingerprint=fingerprint)
        .on_conflict_do_nothing()
    )


# --- OWNER'S HAND-WRITTEN PART: step 2 ----------------------------------------------------------------
# Check your work:  uv run pytest tests/db/test_transactions.py -v -k repository   (Docker must be running)


async def insert_transaction(session: AsyncSession, values: dict[str, Any]) -> Transaction:
    """Saves one row and returns it, with what the database filled in (id, row_version, status)."""
    # The statement:  insert(Transaction).values(**values).returning(Transaction)
    # Run it with  result = await session.scalars(statement)  and return the one row:  result.one()
    statement = insert(Transaction).values(**values).returning(Transaction)
    result = await session.scalars(statement)
    return result.one()


async def read_transaction(session: AsyncSession, transaction_id: uuid.UUID) -> Transaction | None:
    """The row, or None if this user has no such row."""
    # The statement:  select(Transaction).where(Transaction.id == transaction_id)
    # session.scalar(statement) gives the row, or None when nothing matches
    statement = select(Transaction).where(Transaction.id == transaction_id)
    return await session.scalar(statement)
