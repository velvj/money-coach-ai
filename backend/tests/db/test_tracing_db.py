"""BUILD_PLAN 8 pre-check for Brick 1.3: does the psycopg instrumentation trace the ASYNC connections that
SQLAlchemy opens (ARCHITECTURE 3.2 marked it Unverified)? And do database and Redis spans stay free of
values (PRD BR-SG2, ADR-0006)?
"""

from collections.abc import Iterator

import pytest
from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import Actor, user_transaction
from app.core.settings import get_settings
from app.core.telemetry import build_provider
from app.modules.templates.models import Category
from tests.db.conftest import SeededUser

type Users = tuple[SeededUser, SeededUser]


@pytest.fixture
def traced() -> Iterator[tuple[TracerProvider, InMemorySpanExporter]]:
    exporter = InMemorySpanExporter()
    provider = build_provider("test", exporters=[exporter])
    PsycopgInstrumentor().instrument(tracer_provider=provider)
    RedisInstrumentor().instrument(tracer_provider=provider)
    yield provider, exporter
    PsycopgInstrumentor().uninstrument()
    RedisInstrumentor().uninstrument()


def _finished(provider: TracerProvider, exporter: InMemorySpanExporter) -> tuple[ReadableSpan, ...]:
    provider.force_flush()
    return exporter.get_finished_spans()


async def test_async_psycopg_queries_are_traced_without_values(
    users: Users,
    maker: async_sessionmaker[AsyncSession],
    traced: tuple[TracerProvider, InMemorySpanExporter],
) -> None:
    provider, exporter = traced
    a, _ = users
    tracer = provider.get_tracer("test")
    with tracer.start_as_current_span("request") as parent:
        async with user_transaction(Actor(a.id), sessionmaker=maker) as s:
            await s.scalars(select(Category).where(Category.id == a.category_id))
    db_spans = [s for s in _finished(provider, exporter) if s.kind is SpanKind.CLIENT]
    statements = [str((s.attributes or {}).get("db.statement", "")) for s in db_spans]

    assert any("set_config" in st for st in statements)  # the user-context statement
    assert any("money.categories" in st for st in statements)  # the query itself
    trace_id = parent.get_span_context().trace_id
    assert all(s.context is not None and s.context.trace_id == trace_id for s in db_spans)  # same trace

    every_value = [str(v) for s in db_spans for v in (s.attributes or {}).values()]
    assert not [v for v in every_value if str(a.id) in v or str(a.category_id) in v]  # no parameter values


async def test_redis_spans_hide_keys_and_values(traced: tuple[TracerProvider, InMemorySpanExporter]) -> None:
    provider, exporter = traced
    client = Redis.from_url(get_settings().redis_url, decode_responses=True)
    try:
        await client.set("idem:test-user:secret-key", "stored-response-body", ex=5)
        await client.delete("idem:test-user:secret-key")
    finally:
        await client.aclose()
    spans = [s for s in _finished(provider, exporter) if s.kind is SpanKind.CLIENT]
    statements = [str((s.attributes or {}).get("db.statement", "")) for s in spans]
    assert "SET ? ? ? ?" in statements
    every_value = " ".join(str(v) for s in spans for v in (s.attributes or {}).values())
    assert "secret-key" not in every_value and "stored-response-body" not in every_value
