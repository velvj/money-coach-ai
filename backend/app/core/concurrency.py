"""Optimistic locking for edits with `If-Match` (ARCHITECTURE 8, ADR-0012 D8).

Each editable row carries `row_version`. The client sends back the version it read as `If-Match: "<n>"`.
- header missing                   → 428 `precondition-required` (RFC 6585 section 3)
- row not visible to this user / gone → 404 (RLS hides other users' rows, so they look gone too)
- row changed since it was read     → 412 `version-conflict` (RFC 9110 section 15.5.13); the screen reloads

The write itself is one conditional statement, `… WHERE id = :id AND row_version = :v`, so two tabs can never
both win. Only when it matches no row does a second read tell 404 from 412.
"""

import re
import uuid
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError, ProblemType

# a single strong entity tag holding a positive version, e.g. "3" (RFC 9110 8.8.3 entity-tag syntax)
_ETAG = re.compile(r'"([1-9][0-9]{0,17})"')

MISSING_DETAIL = 'Send the version you are editing in an If-Match header, for example If-Match: "3".'
CONFLICT_DETAIL = "This item changed since you opened it. Reload it and make your change again."
NOT_FOUND_DETAIL = "Not found."


def etag(version: int) -> str:
    """The `ETag` / `If-Match` form of a row version."""
    return f'"{version}"'


def parse_if_match(header: str | None) -> int:
    """The version the client read. `*` is refused like a missing header: it would skip the check."""
    value = (header or "").strip()
    if not value or value == "*":
        raise ProblemError(428, ProblemType.PRECONDITION_REQUIRED, MISSING_DETAIL)
    match = _ETAG.fullmatch(value)
    if match is None:
        # weak tags (W/"3"), lists and junk never match a strong comparison (RFC 9110 13.1.1) → 412
        raise ProblemError(412, ProblemType.VERSION_CONFLICT, CONFLICT_DETAIL)
    return int(match.group(1))


async def _raise_miss(session: AsyncSession, model: Any, row_id: uuid.UUID) -> None:
    exists = await session.scalar(select(model.row_version).where(model.id == row_id))
    if exists is None:
        raise ProblemError(404, detail=NOT_FOUND_DETAIL)
    raise ProblemError(412, ProblemType.VERSION_CONFLICT, CONFLICT_DETAIL)


async def update_if_version[M](
    session: AsyncSession, model: type[M], row_id: uuid.UUID, expected: int, values: dict[str, Any]
) -> M:
    """Apply `values` only if the row still has `expected`, bump `row_version`, return the new row.

    The caller adds `updated_at` to `values` where the table should show the edit time.
    """
    m: Any = model
    stmt = (
        update(m)
        .where(m.id == row_id, m.row_version == expected)
        .values(**values, row_version=m.row_version + 1)
        .returning(m)
        # populate_existing: if the session already read this row, it gets the new values too
        .execution_options(synchronize_session=False, populate_existing=True)
    )
    row: M | None = (await session.execute(stmt)).scalar_one_or_none()
    if row is None:
        await _raise_miss(session, m, row_id)
    assert row is not None
    return row


async def delete_if_version(session: AsyncSession, model: Any, row_id: uuid.UUID, expected: int) -> None:
    """Delete the row only if it still has `expected`; 404 or 412 otherwise."""
    stmt = delete(model).where(model.id == row_id, model.row_version == expected).returning(model.id)
    deleted = (await session.execute(stmt.execution_options(synchronize_session=False))).first()
    if deleted is None:
        await _raise_miss(session, model, row_id)
