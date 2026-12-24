"""Cursor helper (ARCHITECTURE 8; PRD LR1-LR4). The database side is in tests/db/test_platform_db.py."""

import base64
import uuid
from datetime import UTC, date, datetime

import pytest

from app.core.errors import ProblemError, ProblemType
from app.core.pagination import (
    DEFAULT_PAGE_SIZE,
    TRANSACTIONS_PAGE_SIZE,
    Page,
    decode_cursor,
    encode_cursor,
    fetch_size,
    make_page,
)


def test_page_sizes_match_the_docs() -> None:
    assert TRANSACTIONS_PAGE_SIZE == 50
    assert DEFAULT_PAGE_SIZE == 20
    assert fetch_size(TRANSACTIONS_PAGE_SIZE) == 51  # DB_DESIGN 7: one row more than the page


def test_round_trip_keeps_types() -> None:
    when = datetime(2026, 12, 24, 10, 30, tzinfo=UTC)
    row_id = uuid.uuid7()
    cursor = encode_cursor(date(2026, 12, 1), when, row_id, 7, "x")
    assert decode_cursor(cursor, (date, datetime, uuid.UUID, int, str)) == (
        date(2026, 12, 1),
        when,
        row_id,
        7,
        "x",
    )


def test_cursor_is_url_safe_and_unpadded() -> None:
    cursor = encode_cursor(datetime.now(UTC), uuid.uuid7())
    assert "=" not in cursor and "+" not in cursor and "/" not in cursor


def test_naive_datetime_is_refused_when_encoding() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        encode_cursor(datetime(2026, 1, 1))


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


@pytest.mark.parametrize(
    "cursor",
    [
        "not base64 at all!",
        _b64(b"not json"),
        _b64(b'{"a": 1}'),  # not a list
        _b64(b'["2026-12-24T10:00:00+00:00"]'),  # one value, two expected
        _b64(b'["yesterday", "0190a000-0000-7000-8000-000000000000"]'),  # bad datetime
        _b64(b'["2026-12-24T10:00:00", "0190a000-0000-7000-8000-000000000000"]'),  # naive datetime
        _b64(b'["2026-12-24T10:00:00+00:00", "not-a-uuid"]'),
        "A" * 600,  # too long
        "",
    ],
)
def test_bad_cursor_is_422_invalid_cursor(cursor: str) -> None:
    with pytest.raises(ProblemError) as caught:
        decode_cursor(cursor, (datetime, uuid.UUID))
    assert caught.value.status == 422
    assert caught.value.type_ is ProblemType.INVALID_CURSOR


def test_int_cursor_refuses_bool_and_str() -> None:
    for raw in (b"[true]", b'["5"]'):
        with pytest.raises(ProblemError):
            decode_cursor(_b64(raw), (int,))


def test_make_page_last_page_has_no_cursor() -> None:
    rows = [(i,) for i in range(3)]
    items, cursor = make_page(rows, 3, lambda r: r)
    assert items == rows and cursor is None


def test_make_page_drops_the_extra_row_and_points_at_the_last_item() -> None:
    rows = [(i,) for i in range(4)]  # page size 3 + 1 extra row
    items, cursor = make_page(rows, 3, lambda r: r)
    assert items == rows[:3]
    assert cursor is not None and decode_cursor(cursor, (int,)) == (2,)


def test_page_model_shape() -> None:
    page = Page[int](items=[1, 2], next_cursor=None)
    assert page.model_dump() == {"items": [1, 2], "next_cursor": None}
