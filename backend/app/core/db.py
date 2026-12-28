"""Async SQLAlchemy engine on psycopg 3 (ADR-0003: one driver, `postgresql+psycopg://`), and the
one-transaction-per-request rule that makes row-level security work (DB_DESIGN 5.1).

The engine is created lazily, so importing the app never opens a connection.

Every request (api), event (worker) and tool call (mcp) runs in ONE transaction that FIRST sets
`app.user_id` and `app.role` with `set_config(…, true)`. `true` = local: the values end at COMMIT or
ROLLBACK, so a pooled connection never carries one user's identity into the next request. Outside a
transaction the setting would end at once and every RLS policy would match nothing (the autocommit trap).
"""

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

import structlog
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

# Every model must be registered before the first ORM statement: the modules' foreign keys point at each
# other's tables (all of them at auth.users), and SQLAlchemy resolves them by name from one MetaData.
import app.core.all_models  # noqa: F401
from app.core.errors import ProblemError, ProblemType
from app.core.settings import get_settings

log = structlog.get_logger()

# ARCHITECTURE 8 "Busy database": lock_not_available and deadlock_detected are retried once, then 503
BUSY_SQLSTATES = frozenset({"55P03", "40P01"})
BUSY_DETAIL = "The service is busy. Try again in a moment."


@lru_cache
def get_engine() -> AsyncEngine:
    # hide_parameters: error text never contains a row's values (ARCHITECTURE section 3.2, structlog note)
    return create_async_engine(get_settings().database_url, pool_pre_ping=True, hide_parameters=True)


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """A session with no user set: only for endpoints that touch no RLS table (or call definer functions)."""
    async with get_sessionmaker()() as session:
        yield session


@dataclass(frozen=True, slots=True)
class Actor:
    """Who is asking: taken from the verified access token (Brick 1.4), never from the request body."""

    user_id: uuid.UUID
    role: Literal["user", "admin"] = "user"


_SET_ACTOR = text(
    "SELECT set_config('app.user_id', CAST(:user_id AS text), true),"
    " set_config('app.role', CAST(:role AS text), true)"
)


async def set_actor(session: AsyncSession, actor: Actor) -> None:
    """DB_DESIGN 5.1. Must run inside the transaction, before any other statement."""
    if not session.in_transaction():
        raise RuntimeError("set_actor needs an open transaction (the autocommit trap, DB_DESIGN 5.1)")
    await session.execute(_SET_ACTOR, {"user_id": str(actor.user_id), "role": actor.role})


@asynccontextmanager
async def user_transaction(
    actor: Actor, *, sessionmaker: async_sessionmaker[AsyncSession] | None = None
) -> AsyncIterator[AsyncSession]:
    """One transaction as `actor`: commits if the block ends normally, rolls back if it raises."""
    maker = sessionmaker or get_sessionmaker()
    async with maker() as session, session.begin():
        await set_actor(session, actor)
        yield session


def is_busy(exc: BaseException) -> bool:
    """True for a lock timeout (55P03) or a deadlock (40P01) reported by PostgreSQL."""
    if not isinstance(exc, DBAPIError):
        return False
    return getattr(exc.orig, "sqlstate", None) in BUSY_SQLSTATES


async def run_as[T](
    actor: Actor,
    work: Callable[[AsyncSession], Awaitable[T]],
    *,
    sessionmaker: async_sessionmaker[AsyncSession] | None = None,
) -> T:
    """Run `work` in one user transaction. A busy database gets one retry in a NEW transaction (the
    first one was rolled back as a whole), then 503 `database-busy`, never a 500 (ARCHITECTURE 8).

    `work` must be safe to run twice: it starts from scratch each time, so build every write inside it.
    """
    for attempt in (1, 2):
        try:
            async with user_transaction(actor, sessionmaker=sessionmaker) as session:
                return await work(session)
        except DBAPIError as exc:
            if not is_busy(exc):
                raise
            log.warning("db.busy", sqlstate=getattr(exc.orig, "sqlstate", None), attempt=attempt)
    raise ProblemError(503, ProblemType.DATABASE_BUSY, BUSY_DETAIL, headers={"Retry-After": "1"})
