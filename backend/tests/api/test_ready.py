"""PRD F18: `GET /ready` says whether Postgres, Redis and Kafka answer, and reports the outbox backlog.

CI has no Kafka in this job, so Kafka is replaced where a test needs it to be up; the real broker is asked in
tests/integration/test_kafka_smoke.py. "Down" is always a real closed port.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Iterator

import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core import readiness
from app.core.db import get_sessionmaker
from app.core.errors import PROBLEM_JSON
from app.core.redis import get_redis
from app.core.settings import get_settings
from app.main import app
from tests.db.conftest import connect

CLOSED_PORT = 1
ALL_OK = {"postgres": "ok", "redis": "ok", "kafka": "ok"}


@pytest.fixture(autouse=True)
def wiring(
    maker: async_sessionmaker[AsyncSession], redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    async def kafka_up(_bootstrap: str) -> bool:
        return True

    monkeypatch.setattr(readiness, "ping_kafka", kafka_up)
    app.dependency_overrides = {get_sessionmaker: lambda: maker, get_redis: lambda: redis}
    yield
    app.dependency_overrides = {}


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        yield client


def assert_not_ready(response: httpx.Response, down: str) -> None:
    assert response.status_code == 503
    assert response.headers["content-type"] == PROBLEM_JSON
    body = response.json()
    assert body["checks"] == ALL_OK | {down: "down"}
    assert body["detail"] == "Not ready."  # never the reason: this address is public
    assert set(body) == {
        "type", "title", "status", "instance", "request_id", "detail", "checks", "outbox"
    }  # fmt: skip


async def test_ready_when_everything_answers(client: httpx.AsyncClient) -> None:
    response = await client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["checks"]) == ("ready", ALL_OK)


async def test_reports_the_outbox_backlog_and_stays_ready(client: httpx.AsyncClient) -> None:
    before = (await client.get("/ready")).json()["outbox"]["unpublished"]
    insert = (
        "INSERT INTO ops.outbox (topic, msg_key, payload, created_at, published_at)"
        " VALUES ('test.ready', 'k', '{}', now() - interval '90 seconds', %s) RETURNING id"
    )
    with connect("mc_owner") as conn:
        ids = [conn.execute(insert, (published,)).fetchone()[0] for published in (None, "2026-01-01")]  # type: ignore[index]
        try:
            response = await client.get("/ready")
        finally:
            conn.execute("DELETE FROM ops.outbox WHERE id = ANY(%s)", (ids,))
    assert response.status_code == 200
    outbox = response.json()["outbox"]
    assert outbox["unpublished"] == before + 1  # the published one doesn't count
    assert outbox["oldest_seconds"] >= 90


async def test_postgres_down(client: httpx.AsyncClient) -> None:
    engine = create_async_engine(get_settings().database_url.set(port=CLOSED_PORT), poolclass=NullPool)
    app.dependency_overrides[get_sessionmaker] = lambda: async_sessionmaker(engine)
    response = await client.get("/ready")
    assert_not_ready(response, "postgres")
    assert response.json()["outbox"] is None


async def test_redis_down(client: httpx.AsyncClient) -> None:
    app.dependency_overrides[get_redis] = lambda: Redis(host="127.0.0.1", port=CLOSED_PORT)
    assert_not_ready(await client.get("/ready"), "redis")


async def test_kafka_down(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()  # the real check …
    monkeypatch.setattr("app.main.settings.kafka_bootstrap", f"127.0.0.1:{CLOSED_PORT}")  # … at a closed port
    assert_not_ready(await client.get("/ready"), "kafka")


async def test_a_service_that_hangs_counts_as_down(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def hang(_bootstrap: str) -> bool:
        await asyncio.sleep(30)
        return True

    monkeypatch.setattr(readiness, "ping_kafka", hang)
    monkeypatch.setattr(readiness, "CHECK_TIMEOUT_S", 0.5)
    start = time.perf_counter()
    assert_not_ready(await client.get("/ready"), "kafka")
    assert time.perf_counter() - start < 5
