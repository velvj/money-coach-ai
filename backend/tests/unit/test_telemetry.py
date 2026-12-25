"""Tracing for the API (ADR-0006; BUILD_PLAN 1.3 "Done when": a request's trace ID is the same in the
log line and in the trace). An in-memory exporter stands in for Jaeger; the global tracer stays off.
"""

import json
from collections.abc import AsyncIterator

import pytest
import structlog
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind

from app.core.errors import ProblemError, ProblemType, install_error_handlers
from app.core.logging import configure_logging
from app.core.request_id import install_request_id
from app.core.telemetry import build_provider, instrument_fastapi

TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def provider(exporter: InMemorySpanExporter) -> TracerProvider:
    return build_provider("api", exporters=[exporter])


@pytest.fixture
async def client(provider: TracerProvider) -> AsyncIterator[AsyncClient]:
    """The same wiring as app/main.py, on a fresh app."""
    app = FastAPI(telemetry={"tracing": False, "metrics": False, "logs": False})
    install_error_handlers(app)
    install_request_id(app)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/hello")
    async def hello() -> dict[str, str]:
        structlog.get_logger().info("test.hello", password="hunter2")  # noqa: S106
        return {"ok": "yes"}

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("card 4111 1111 1111 1111")  # text that must never reach the client

    @app.get("/fail")
    async def fail() -> None:
        raise ProblemError(409, ProblemType.POSSIBLE_DUPLICATE, "dup")

    instrument_fastapi(app, provider)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def _server_spans(provider: TracerProvider, exporter: InMemorySpanExporter) -> list[ReadableSpan]:
    provider.force_flush()
    return [s for s in exporter.get_finished_spans() if s.kind is SpanKind.SERVER]


async def test_request_id_is_the_trace_id(
    client: AsyncClient, provider: TracerProvider, exporter: InMemorySpanExporter
) -> None:
    r = await client.get("/fail")
    assert r.status_code == 409
    (span,) = _server_spans(provider, exporter)
    assert span.context is not None
    assert r.json()["request_id"] == format(span.context.trace_id, "032x")


async def test_log_line_carries_the_same_trace_id(
    client: AsyncClient,
    provider: TracerProvider,
    exporter: InMemorySpanExporter,
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")
    structlog.reset_defaults()  # drop loggers cached by an earlier configuration
    configure_logging("INFO")
    capsys.readouterr()
    await client.get("/hello")
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if "test.hello" in line]
    (span,) = _server_spans(provider, exporter)
    assert span.context is not None
    trace_id = format(span.context.trace_id, "032x")
    assert lines[0]["trace_id"] == trace_id
    assert lines[0]["request_id"] == trace_id
    assert lines[0]["password"] == "[REDACTED]"  # noqa: S105


async def test_incoming_traceparent_is_continued(
    client: AsyncClient, provider: TracerProvider, exporter: InMemorySpanExporter
) -> None:
    r = await client.get("/fail", headers={"traceparent": f"00-{TRACE_ID}-00f067aa0ba902b7-01"})
    assert r.json()["request_id"] == TRACE_ID
    (span,) = _server_spans(provider, exporter)
    assert span.context is not None and format(span.context.trace_id, "032x") == TRACE_ID


async def test_health_is_not_traced(
    client: AsyncClient, provider: TracerProvider, exporter: InMemorySpanExporter
) -> None:
    await client.get("/health")
    provider.force_flush()
    assert exporter.get_finished_spans() == ()


async def test_query_values_never_reach_a_span(
    client: AsyncClient, provider: TracerProvider, exporter: InMemorySpanExporter
) -> None:
    await client.get("/hello?email=asha%40example.com&cursor=abc")
    provider.force_flush()
    spans = exporter.get_finished_spans()
    assert spans
    values = [str(v) for s in spans for v in (s.attributes or {}).values()]
    assert not [v for v in values if "asha" in v or "abc" in v]
    assert any("email=REDACTED" in v for v in values)  # the key stays, the value is masked


def test_service_name(provider: TracerProvider) -> None:
    assert provider.resource.attributes["service.name"] == "moneycoach-api"


async def test_outbound_httpx_spans_mask_query_values(
    provider: TracerProvider, exporter: InMemorySpanExporter
) -> None:
    import httpx
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={}))
    async with httpx.AsyncClient(transport=transport) as outbound:
        HTTPXClientInstrumentor.instrument_client(outbound, tracer_provider=provider)
        await outbound.get("https://api.frankfurter.dev/v1/latest?base=INR&symbols=USD")
    provider.force_flush()
    (span,) = [s for s in exporter.get_finished_spans() if s.kind is SpanKind.CLIENT]
    urls = [str(v) for k, v in (span.attributes or {}).items() if "url" in k]
    assert urls and all("INR" not in u and "base=REDACTED" in u for u in urls)


async def test_unhandled_error_is_logged_under_the_users_request_id(
    client: AsyncClient,
    provider: TracerProvider,
    exporter: InMemorySpanExporter,
    capsys: pytest.CaptureFixture[str],
) -> None:
    structlog.reset_defaults()
    configure_logging("INFO")
    capsys.readouterr()
    r = await client.get("/boom")
    assert r.status_code == 500
    body = r.json()
    assert "4111" not in r.text  # BR-AD1: the exception text stays in the log
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if "request.unhandled_error" in x]
    assert lines[0]["request_id"] == body["request_id"]
    assert lines[0]["error_type"] == "RuntimeError"
    (span,) = _server_spans(provider, exporter)
    assert span.context is not None and format(span.context.trace_id, "032x") == body["request_id"]
