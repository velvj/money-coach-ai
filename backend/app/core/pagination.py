"""Cursor paging for every growing list (ARCHITECTURE 8; PRD BR-L1, LR1-LR4).

- The answer is `{items, next_cursor}`; `next_cursor` is null on the last page (the screen hides "Load more").
- The cursor is opaque to the client: URL-safe base64 of the last row's sort key + `id`.
- Lists are newest first with `id` (a time-ordered UUIDv7) as the tie-breaker, so a row added between two
  pages causes no duplicate and no skip: the next page is a keyset seek, `(sort, id) < (cursor)`, which uses
  each list's `(…, created_at desc, id desc)` index. OFFSET is never used.
- Each query reads `page_size + 1` rows; the extra row is not returned, it only says whether a next page
  exists (DB_DESIGN 7).
"""

import base64
import binascii
import json
import uuid
from collections.abc import Callable, Sequence
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import ColumnElement, literal, tuple_

from app.core.errors import ProblemError, ProblemType

TRANSACTIONS_PAGE_SIZE = 50  # ARCHITECTURE 8
DEFAULT_PAGE_SIZE = 20  # every other paged list, chat messages included (PRD LR2)

MAX_CURSOR_LENGTH = 512  # a real cursor is under 150 characters; longer input is refused before decoding
INVALID_CURSOR_DETAIL = "This list position is no longer valid. Reload the list."

type CursorValue = datetime | date | uuid.UUID | int | str


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None


def _dump(value: CursorValue) -> str | int:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError("cursor datetimes must be timezone-aware (timestamptz)")
        return value.isoformat()
    if isinstance(value, (date, uuid.UUID)):
        return str(value)
    if isinstance(value, bool):
        raise TypeError("bool is not a cursor value")
    return value


def encode_cursor(*values: CursorValue) -> str:
    raw = json.dumps([_dump(v) for v in values], separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode()).rstrip(b"=").decode("ascii")


def _load(raw: Any, kind: type) -> CursorValue:
    if kind is datetime:
        parsed = datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            raise ValueError("naive datetime")
        return parsed
    if kind is date:
        return date.fromisoformat(raw)
    if kind is uuid.UUID:
        return uuid.UUID(raw)
    if kind is int:
        if type(raw) is not int:
            raise ValueError("not an int")
        return raw
    if kind is str:
        if not isinstance(raw, str):
            raise ValueError("not a str")
        return raw
    raise TypeError(f"unsupported cursor type {kind!r}")


def decode_cursor(cursor: str, types: Sequence[type]) -> tuple[CursorValue, ...]:
    """Decode and type-check a cursor; anything else, tampered or stale, is 422 `invalid-cursor`."""
    try:
        if len(cursor) > MAX_CURSOR_LENGTH:
            raise ValueError("too long")
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        if not isinstance(raw, list) or len(raw) != len(types):
            raise ValueError("wrong shape")
        return tuple(_load(r, k) for r, k in zip(raw, types, strict=True))
    except (ValueError, TypeError, binascii.Error, UnicodeError) as exc:
        raise ProblemError(422, ProblemType.INVALID_CURSOR, INVALID_CURSOR_DETAIL) from exc


def after_cursor(columns: Sequence[ColumnElement[Any]], values: Sequence[CursorValue]) -> ColumnElement[bool]:
    """WHERE clause for the next page of a newest-first list: `(sort_key, id) < (cursor values)`.

    A row comparison, so PostgreSQL can seek the `(…, sort_key desc, id desc)` index directly.
    """
    if len(columns) != len(values):
        raise ValueError("one cursor value per column")
    bound = [literal(v, type_=c.type) for c, v in zip(columns, values, strict=True)]
    return tuple_(*columns) < tuple_(*bound)


def fetch_size(page_size: int) -> int:
    """LIMIT for the query: one row more than the page (DB_DESIGN 7)."""
    return page_size + 1


def make_page[R](
    rows: Sequence[R], page_size: int, cursor_of: Callable[[R], tuple[CursorValue, ...]]
) -> tuple[list[R], str | None]:
    """Split the `page_size + 1` rows into the page and the next cursor (None on the last page)."""
    if len(rows) <= page_size:
        return list(rows), None
    items = list(rows[:page_size])
    return items, encode_cursor(*cursor_of(items[-1]))
