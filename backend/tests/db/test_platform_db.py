"""Brick 1.2 platform helpers against the real database, as mc_app (RLS enforced).

- user context: one transaction that first sets the user; a query with no WHERE sees only that user's rows
- cursor paging: walks a list with no duplicate and no skip, even when every row has the same timestamp
- If-Match: conditional update and delete → new version, 412 or 404
- outbox.write: outbox row + version bump, bump last (enforced), bump hits exactly one row (L5)
- busy database: a lock timeout is retried once, then 503 `database-busy`
"""

import uuid
from datetime import datetime
from typing import Any

import pytest
from sqlalchemy import func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.concurrency import delete_if_version, update_if_version
from app.core.db import Actor, run_as, set_actor, user_transaction
from app.core.errors import ProblemError, ProblemType
from app.core.pagination import after_cursor, decode_cursor, fetch_size, make_page
from app.events import outbox
from app.events.models import Outbox
from app.modules.coach.models import ChatThread
from app.modules.notifications.models import Notification
from app.modules.templates.models import Category
from app.modules.users.models import DataVersion
from tests.db.conftest import SeededUser, connect, rolled_back

type Users = tuple[SeededUser, SeededUser]
type Maker = async_sessionmaker[AsyncSession]

# --- user context (DB_DESIGN 5.1) -------------------------------------------------------------------


async def test_user_transaction_sees_only_own_rows(users: Users, maker: Maker) -> None:
    a, b = users
    async with user_transaction(Actor(a.id), sessionmaker=maker) as s:
        owners = set((await s.scalars(select(Category.user_id))).all())  # no WHERE on purpose
        assert owners == {a.id}
        assert await s.scalar(text("SELECT current_setting('app.user_id', true)")) == str(a.id)
        assert await s.scalar(text("SELECT current_setting('app.role', true)")) == "user"
        assert await s.get(Category, b.category_id) is None


async def test_set_actor_refuses_to_run_outside_a_transaction(users: Users, maker: Maker) -> None:
    async with maker() as s:
        with pytest.raises(RuntimeError, match="autocommit trap"):
            await set_actor(s, Actor(users[0].id))


async def test_user_transaction_rolls_back_on_error(users: Users, maker: Maker) -> None:
    a, _ = users
    with pytest.raises(ZeroDivisionError):
        async with user_transaction(Actor(a.id), sessionmaker=maker) as s:
            await s.execute(update(Category).where(Category.id == a.category_id).values(name="Changed"))
            _ = 1 / 0
    async with user_transaction(Actor(a.id), sessionmaker=maker) as s:
        assert (await s.get(Category, a.category_id)).name != "Changed"  # type: ignore[union-attr]


# --- cursor paging (ARCHITECTURE 8, LR1-LR4) --------------------------------------------------------


async def test_cursor_walks_every_row_once_with_equal_timestamps(users: Users, maker: Maker) -> None:
    a, _ = users
    async with rolled_back(maker, Actor(a.id)) as s:
        # 5 more notifications in one transaction: all share created_at = now(), so only `id` breaks ties
        await s.execute(insert(Notification), [{"user_id": a.id, "kind": "budget_warning"}] * 5)
        expected = (
            await s.scalars(
                select(Notification.id).order_by(Notification.created_at.desc(), Notification.id.desc())
            )
        ).all()
        assert len(expected) == 6  # + the seeded one

        seen: list[uuid.UUID] = []
        cursor: str | None = None
        pages = 0
        while True:
            q = select(Notification).order_by(Notification.created_at.desc(), Notification.id.desc())
            if cursor:
                values = decode_cursor(cursor, (datetime, uuid.UUID))
                q = q.where(after_cursor([Notification.created_at, Notification.id], values))
            rows = (await s.scalars(q.limit(fetch_size(2)))).all()
            items, cursor = make_page(rows, 2, lambda n: (n.created_at, n.id))
            seen += [n.id for n in items]
            pages += 1
            if cursor is None:
                break
        assert seen == list(expected)  # same order, no duplicate, no skip
        assert pages == 3


# --- If-Match (ADR-0012 D8) -------------------------------------------------------------------------


async def test_update_if_version_bumps_the_version(users: Users, maker: Maker) -> None:
    a, _ = users
    async with rolled_back(maker, Actor(a.id)) as s:
        before = await s.scalar(select(Category.row_version).where(Category.id == a.category_id))
        assert before is not None
        row = await update_if_version(s, Category, a.category_id, before, {"name": "Groceries"})
        assert (row.name, row.row_version) == ("Groceries", before + 1)


async def test_stale_version_is_412(users: Users, maker: Maker) -> None:
    a, _ = users
    async with rolled_back(maker, Actor(a.id)) as s:
        current = await s.scalar(select(Category.row_version).where(Category.id == a.category_id))
        assert current is not None
        await update_if_version(s, Category, a.category_id, current, {"name": "Tab one"})
        with pytest.raises(ProblemError) as caught:  # the second tab still holds the old version
            await update_if_version(s, Category, a.category_id, current, {"name": "Tab two"})
        assert caught.value.status == 412 and caught.value.type_ is ProblemType.VERSION_CONFLICT
        assert await s.scalar(select(Category.name).where(Category.id == a.category_id)) == "Tab one"


@pytest.mark.parametrize("whose", ["other user", "missing"])
async def test_other_users_or_missing_row_is_404(users: Users, maker: Maker, whose: str) -> None:
    a, b = users
    target = b.category_id if whose == "other user" else uuid.uuid7()
    async with rolled_back(maker, Actor(a.id)) as s:
        for attempt in (
            update_if_version(s, Category, target, 1, {"name": "Hijack"}),
            delete_if_version(s, Category, target, 1),
        ):
            with pytest.raises(ProblemError) as caught:
                await attempt
            assert caught.value.status == 404  # never 412: that would confirm the row exists


async def test_delete_if_version(users: Users, maker: Maker) -> None:
    a, _ = users
    async with rolled_back(maker, Actor(a.id)) as s:
        thread_id = a.thread_id
        v = await s.scalar(select(ChatThread.row_version).where(ChatThread.id == thread_id))
        assert v is not None
        with pytest.raises(ProblemError) as caught:
            await delete_if_version(s, ChatThread, thread_id, v + 1)
        assert caught.value.status == 412
        await delete_if_version(s, ChatThread, thread_id, v)
        assert await s.get(ChatThread, thread_id) is None


# --- outbox.write (MM5 + MM5a) ----------------------------------------------------------------------


async def _version(s: AsyncSession, user_id: uuid.UUID) -> int:
    v = await s.scalar(select(DataVersion.version).where(DataVersion.user_id == user_id))
    assert v is not None
    return v


async def test_outbox_write_inserts_event_and_bumps_version(users: Users, maker: Maker) -> None:
    a, _ = users
    data: dict[str, Any] = {"source": "manual", "pairs": [[a.category_id, "2026-12-01"]]}
    async with rolled_back(maker, Actor(a.id)) as s:
        before = await _version(s, a.id)
        newest_before = await s.scalar(select(func.max(Outbox.id)))
        await outbox.write(
            s, [outbox.Event("transactions.changed", str(a.id), data)], producer="api", bump_version_for=a.id
        )
        assert await _version(s, a.id) == before + 1
        row = (await s.scalars(select(Outbox).where(Outbox.id > (newest_before or 0)))).one()
        assert (row.topic, row.msg_key, row.published_at) == ("transactions.changed", str(a.id), None)
        assert row.payload == {"source": "manual", "pairs": [[str(a.category_id), "2026-12-01"]]}
        assert row.headers["ce_type"] == "moneycoach.transactions.changed.v1"
        assert row.headers["ce_subject"] == str(a.id)


async def test_no_write_after_the_version_bump(users: Users, maker: Maker) -> None:
    a, _ = users
    async with rolled_back(maker, Actor(a.id)) as s:
        await outbox.write(s, [], producer="api", bump_version_for=a.id)
        with pytest.raises(outbox.OutboxOrderError):
            await s.execute(update(Category).where(Category.id == a.category_id).values(name="Late"))
        with pytest.raises(outbox.OutboxOrderError):
            await s.execute(
                text("UPDATE money.categories SET name = 'Late' WHERE id = :id"), {"id": a.category_id}
            )
        with pytest.raises(outbox.OutboxOrderError):
            await outbox.write(s, [outbox.Event("transactions.changed", str(a.id), {})], producer="api")
        assert await _version(s, a.id) >= 0  # reads are still fine


async def test_order_flag_is_cleared_for_the_next_transaction(users: Users, maker: Maker) -> None:
    a, _ = users
    async with maker() as s:
        tx = await s.begin()
        await set_actor(s, Actor(a.id))
        await outbox.write(s, [], producer="api", bump_version_for=a.id)
        await tx.rollback()
        tx = await s.begin()
        await set_actor(s, Actor(a.id))
        await s.execute(update(Category).where(Category.id == a.category_id).values(name="Fine"))  # no error
        await tx.rollback()


@pytest.mark.parametrize("whose", ["other user", "missing"])
async def test_version_bump_must_hit_exactly_one_row(users: Users, maker: Maker, whose: str) -> None:
    a, b = users
    target = b.id if whose == "other user" else uuid.uuid7()  # B's row is hidden from A by RLS
    async with rolled_back(maker, Actor(a.id)) as s:
        with pytest.raises(outbox.OutboxOrderError, match="exactly one row"):
            await outbox.write(s, [], producer="api", bump_version_for=target)


async def test_outbox_write_needs_an_open_transaction(maker: Maker) -> None:
    async with maker() as s:
        with pytest.raises(outbox.OutboxOrderError, match="open transaction"):
            await outbox.write(s, [], producer="api")


# --- busy database: retry once, then 503 (ARCHITECTURE 8) --------------------------------------------


async def _lock_data_version(s: AsyncSession, user_id: uuid.UUID) -> None:
    await s.execute(text("SET LOCAL lock_timeout = '200ms'"))
    await s.execute(select(DataVersion.version).where(DataVersion.user_id == user_id).with_for_update())


async def test_lock_timeout_is_retried_once_then_503(users: Users, maker: Maker) -> None:
    a, _ = users
    attempts = 0

    async def work(s: AsyncSession) -> None:
        nonlocal attempts
        attempts += 1
        await _lock_data_version(s, a.id)

    with connect("mc_owner") as holder, holder.transaction(force_rollback=True):
        holder.execute("SELECT 1 FROM money.data_versions WHERE user_id = %s FOR UPDATE", (a.id,))
        with pytest.raises(ProblemError) as caught:
            await run_as(Actor(a.id), work, sessionmaker=maker)
    assert attempts == 2
    assert caught.value.status == 503 and caught.value.type_ is ProblemType.DATABASE_BUSY
    assert caught.value.headers == {"Retry-After": "1"}


async def test_retry_succeeds_when_the_lock_is_gone(users: Users, maker: Maker) -> None:
    a, _ = users
    attempts = 0
    holder = connect("mc_owner")
    holder.autocommit = False
    holder.execute("SELECT 1 FROM money.data_versions WHERE user_id = %s FOR UPDATE", (a.id,))

    async def work(s: AsyncSession) -> str:
        nonlocal attempts
        attempts += 1
        if attempts == 2:
            holder.rollback()  # the other transaction ends between the two tries
        await _lock_data_version(s, a.id)
        return "saved"

    try:
        assert await run_as(Actor(a.id), work, sessionmaker=maker) == "saved"
        assert attempts == 2
    finally:
        holder.close()
