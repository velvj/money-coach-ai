"""Async SQLAlchemy engine on psycopg 3 (ADR-0003: one driver, `postgresql+psycopg://`).

The engine is created lazily, so importing the app never opens a connection.
"""

from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.settings import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    # hide_parameters: error text never contains a row's values (ARCHITECTURE section 3.2, structlog note)
    return create_async_engine(get_settings().database_url, pool_pre_ping=True, hide_parameters=True)


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session
