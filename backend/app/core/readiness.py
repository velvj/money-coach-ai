"""`GET /ready` (PRD F18; ARCHITECTURE 8 "Ops"): can this API reach Postgres, Redis and Kafka right now?

`/health` says the process is alive; `/ready` says it can do its work. The answer names what is down but never
why: the reason goes to the log, because anyone can call this address. The outbox backlog (ADR-0002) is only
reported. A growing backlog means the relay or Kafka is stuck, but the API can still serve requests.
"""

import asyncio
from collections.abc import Awaitable
from typing import Literal

import structlog
from aiokafka.admin import AIOKafkaAdminClient
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import ProblemError

log = structlog.get_logger()

CHECK_TIMEOUT_S = 2.0  # each; they run at the same time


class OutboxBacklog(BaseModel):
    unpublished: int
    oldest_seconds: int | None  # how long the oldest event has waited; None when nothing waits


class Readiness(BaseModel):
    status: Literal["ready"] = "ready"
    checks: dict[str, Literal["ok", "down"]]
    outbox: OutboxBacklog | None


async def read_backlog(maker: async_sessionmaker[AsyncSession]) -> OutboxBacklog:
    """Also the Postgres check. No user is set: the outbox has no row-level security."""
    async with maker() as session:
        row = (
            await session.execute(
                text(
                    "SELECT count(*), CAST(extract(epoch FROM now() - min(created_at)) AS int)"
                    " FROM ops.outbox WHERE published_at IS NULL"
                )
            )
        ).one()
    return OutboxBacklog(unpublished=row[0], oldest_seconds=row[1])


async def ping_redis(redis: Redis) -> bool:
    return bool(await redis.ping())


async def ping_kafka(bootstrap: str) -> bool:
    """Asks the broker for its cluster details, so an open port alone is not enough."""
    client = AIOKafkaAdminClient(
        bootstrap_servers=bootstrap, request_timeout_ms=int(CHECK_TIMEOUT_S * 1000), client_id="readiness"
    )
    try:
        await client.start()
    finally:
        await client.close()
    return True


async def _try[T](name: str, check: Awaitable[T]) -> T | None:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_S):
            return await check
    except Exception as exc:
        log.warning("ready.check_failed", check=name, error=type(exc).__name__)
        return None


async def check_readiness(
    maker: async_sessionmaker[AsyncSession], redis: Redis, kafka_bootstrap: str
) -> Readiness:
    """Returns when everything answers; otherwise 503 with the same `checks` and `outbox` fields."""
    backlog, redis_ok, kafka_ok = await asyncio.gather(
        _try("postgres", read_backlog(maker)),
        _try("redis", ping_redis(redis)),
        _try("kafka", ping_kafka(kafka_bootstrap)),
    )
    result = Readiness(
        checks={
            "postgres": "ok" if backlog else "down",
            "redis": "ok" if redis_ok else "down",
            "kafka": "ok" if kafka_ok else "down",
        },
        outbox=backlog,
    )
    if "down" in result.checks.values():
        raise ProblemError(503, detail="Not ready.", **result.model_dump(include={"checks", "outbox"}))
    return result
