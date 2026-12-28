"""The specification for the OWNER'S hand-written refresh rotation (app/modules/auth/rotation.py;
PRD BR-A3, BR-A7; ARCHITECTURE 11 "Refresh" steps 3-4). Needs Postgres (Docker).

Run only these while you write it:   uv run pytest tests/db/test_refresh_rotation.py -v
"""

import asyncio
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import Actor, user_transaction
from app.core.security import hash_token
from app.modules.auth import repository
from app.modules.auth.rotation import Rejected, Rotated, rotate_refresh_token
from app.modules.auth.tokens_store import issue_refresh_token
from tests.db.conftest import connect

type Maker = async_sessionmaker[AsyncSession]


@pytest.fixture
def make_user() -> Iterator[Callable[..., uuid.UUID]]:
    """Creates fresh users (as mc_owner), so a revoked family never leaks into another test."""
    made: list[uuid.UUID] = []

    def _make(role: str = "user", active: bool = True) -> uuid.UUID:
        uid = uuid.uuid7()
        with connect("mc_owner") as conn, conn.transaction():
            conn.execute("SELECT set_config('app.role', 'admin', true)")  # users_guard: role/is_active
            conn.execute(
                "INSERT INTO auth.users (id, email, password_hash, role, is_active)"
                " VALUES (%s, %s, 'x', %s, %s)",
                (uid, f"rot-{uid}@test.local", role, active),
            )
            conn.execute("INSERT INTO money.data_versions (user_id) VALUES (%s)", (uid,))
        made.append(uid)
        return uid

    yield _make
    with connect("mc_owner") as conn:
        conn.execute("DELETE FROM auth.users WHERE id = ANY(%s)", (made,))


async def _issue(maker: Maker, uid: uuid.UUID) -> str:
    async with user_transaction(Actor(uid), sessionmaker=maker) as s:
        return await issue_refresh_token(s, uid)


async def _rotate(maker: Maker, uid: uuid.UUID, raw: str) -> Rotated | Rejected:
    async with user_transaction(Actor(uid), sessionmaker=maker) as s:  # commits, like the real caller
        return await rotate_refresh_token(s, token_hash=hash_token(raw), user_id=uid)


async def _row(maker: Maker, uid: uuid.UUID, raw: str) -> repository.RefreshRow:
    async with user_transaction(Actor(uid), sessionmaker=maker) as s:
        row = await repository.read_token(s, hash_token(raw))
    assert row is not None
    return row


async def test_rotation_issues_a_new_token_in_the_same_family(
    maker: Maker, make_user: Callable[..., uuid.UUID]
) -> None:
    uid = make_user()
    first = await _issue(maker, uid)
    outcome = await _rotate(maker, uid, first)

    assert isinstance(outcome, Rotated)
    assert outcome.refresh_token != first and outcome.role == "user"
    old, new = await _row(maker, uid, first), await _row(maker, uid, outcome.refresh_token)
    assert old.used_at is not None  # the presented token can't be used again
    assert new.used_at is None and new.revoked_at is None
    assert new.family_id == old.family_id == outcome.family_id  # same session chain (BR-A3)


async def test_reuse_revokes_the_whole_family(maker: Maker, make_user: Callable[..., uuid.UUID]) -> None:
    uid = make_user()
    first = await _issue(maker, uid)
    second = await _rotate(maker, uid, first)
    assert isinstance(second, Rotated)

    assert await _rotate(maker, uid, first) is Rejected.REUSED  # the stolen old token comes back
    assert (await _row(maker, uid, second.refresh_token)).revoked_at is not None  # the thief's chain is dead
    assert await _rotate(maker, uid, second.refresh_token) is Rejected.INVALID


async def test_other_sessions_survive_a_reuse(maker: Maker, make_user: Callable[..., uuid.UUID]) -> None:
    uid = make_user()
    laptop, phone = await _issue(maker, uid), await _issue(maker, uid)  # two logins = two families
    await _rotate(maker, uid, laptop)
    assert await _rotate(maker, uid, laptop) is Rejected.REUSED
    assert isinstance(await _rotate(maker, uid, phone), Rotated)


async def test_revoked_or_expired_or_unknown_is_invalid(
    maker: Maker, make_user: Callable[..., uuid.UUID]
) -> None:
    uid = make_user()
    revoked, expired = await _issue(maker, uid), await _issue(maker, uid)
    async with user_transaction(Actor(uid), sessionmaker=maker) as s:
        await s.execute(
            text("UPDATE auth.refresh_tokens SET revoked_at = now() WHERE token_hash = :h"),
            {"h": hash_token(revoked)},
        )
        await s.execute(
            text("UPDATE auth.refresh_tokens SET expires_at = :t WHERE token_hash = :h"),
            {"h": hash_token(expired), "t": datetime.now(UTC) - timedelta(seconds=1)},
        )
    assert await _rotate(maker, uid, revoked) is Rejected.INVALID
    assert await _rotate(maker, uid, expired) is Rejected.INVALID
    assert await _rotate(maker, uid, "never-issued") is Rejected.INVALID


async def test_disabled_user_changes_nothing(maker: Maker, make_user: Callable[..., uuid.UUID]) -> None:
    uid = make_user(active=False)
    raw = await _issue(maker, uid)
    assert await _rotate(maker, uid, raw) is Rejected.DISABLED  # → 403 account-disabled (BR-A7)
    assert (await _row(maker, uid, raw)).used_at is None


async def test_role_comes_from_the_database(maker: Maker, make_user: Callable[..., uuid.UUID]) -> None:
    uid = make_user(role="admin")
    outcome = await _rotate(maker, uid, await _issue(maker, uid))
    assert isinstance(outcome, Rotated) and outcome.role == "admin"


async def test_two_refreshes_at_once_never_both_win(
    maker: Maker, make_user: Callable[..., uuid.UUID]
) -> None:
    """ARCHITECTURE 11: the atomic UPDATE means one wins; the other looks like reuse (the client's Web Lock
    keeps a real browser from ever doing this, section 9)."""
    uid = make_user()
    raw = await _issue(maker, uid)
    outcomes = await asyncio.gather(_rotate(maker, uid, raw), _rotate(maker, uid, raw))
    assert sum(isinstance(o, Rotated) for o in outcomes) == 1
    assert Rejected.REUSED in outcomes
