"""OpenTelemetry tracing (ADR-0006; ARCHITECTURE 3.2, 13; PRD F18).

api, worker and mcp each export spans over OTLP/HTTP to Jaeger (laptop) and propagate W3C `traceparent`.
Instrumented libraries: FastAPI (server spans), psycopg (database, sync and async), redis, httpx (outbound).

Privacy (PRD BR-SG2, ADR-0006): spans never carry prompt, chat or description text, and database spans
record statements without parameter values:
- psycopg: `capture_parameters` stays False (the default), so a span shows `… WHERE id = %(id)s`, not the id.
- redis: the instrumentation records only `COMMAND ? ?`, never keys or values.
- URLs: the ASGI and httpx spans keep the query string, and the library masks only cloud signatures. Query
  values can be personal (`GET /admin/users?email=`), so every value is masked (`mask_url_attributes`).

FastAPI 0.168 can also trace natively. ADR-0006 chose the contrib instrumentation, and FastAPI stands aside
when that middleware is present; the native telemetry is also switched off explicitly in main.py.
"""

from collections.abc import Iterable
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, Span, SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter

from app.core.settings import get_settings

# Health checks run every few seconds from Compose; tracing them would bury the real requests.
EXCLUDED_URLS = "health"

REDACTED = "REDACTED"
# Attributes that may hold a full URL or a query string: old and new HTTP semantic conventions
_URL_ATTRIBUTES = ("http.url", "url.full")
_TARGET_ATTRIBUTES = ("http.target",)
_QUERY_ATTRIBUTES = ("url.query",)


def _mask_query(query: str) -> str:
    pairs = parse_qsl(query, keep_blank_values=True)
    return urlencode([(key, REDACTED) for key, _ in pairs], safe=REDACTED)


def _mask_url(url: str) -> str:
    parts = urlsplit(url)
    if not parts.query:
        return url
    return urlunsplit(parts._replace(query=_mask_query(parts.query)))


def _mask_target(target: str) -> str:
    path, sep, query = target.partition("?")
    return f"{path}?{_mask_query(query)}" if sep else target


def mask_url_attributes(span: Span | trace.Span) -> None:
    """Mask every query value in the URL attributes; keys stay (they show which filter was used)."""
    attributes = getattr(span, "attributes", None) or {}
    changes: dict[str, str] = {}
    for key in _URL_ATTRIBUTES:
        if isinstance(value := attributes.get(key), str):
            changes[key] = _mask_url(value)
    for key in _TARGET_ATTRIBUTES:
        if isinstance(value := attributes.get(key), str):
            changes[key] = _mask_target(value)
    for key in _QUERY_ATTRIBUTES:
        if isinstance(value := attributes.get(key), str):
            changes[key] = _mask_query(value)
    if changes:
        span.set_attributes(changes)


def server_request_hook(span: trace.Span, _scope: dict[str, Any]) -> None:
    """The ASGI middleware sets the URL attributes again right after the span starts, so the processor below
    is too early for server spans; this hook runs after that second write."""
    if span.is_recording():
        mask_url_attributes(span)


class QueryRedactingProcessor(SpanProcessor):
    """Masks query values on every span when it starts (outbound httpx calls and any other instrumentation).
    Register it before the exporting processor."""

    def on_start(self, span: Span, parent_context: Context | None = None) -> None:
        mask_url_attributes(span)

    def on_end(self, span: ReadableSpan) -> None:
        return None


def build_provider(service: str, exporters: Iterable[SpanExporter] | None = None) -> TracerProvider:
    """A tracer provider for one process. `exporters` replaces the OTLP exporter (tests: in-memory)."""
    settings = get_settings()
    resource = Resource.create(
        {"service.name": f"moneycoach-{service}", "deployment.environment.name": settings.app_env}
    )
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(QueryRedactingProcessor())  # first: mask before any exporter sees the span
    if exporters is None:
        exporters = [OTLPSpanExporter(endpoint=f"{settings.otel_exporter_otlp_endpoint}/v1/traces")]
    for exporter in exporters:
        provider.add_span_processor(BatchSpanProcessor(exporter))
    return provider


def instrument_libraries(provider: TracerProvider) -> None:
    """psycopg (incl. AsyncConnection), redis and httpx. Each is process-wide; a second call is a no-op."""
    PsycopgInstrumentor().instrument(tracer_provider=provider)
    RedisInstrumentor().instrument(tracer_provider=provider)
    HTTPXClientInstrumentor().instrument(tracer_provider=provider)


def uninstrument_libraries() -> None:
    for instrumentor in (PsycopgInstrumentor(), RedisInstrumentor(), HTTPXClientInstrumentor()):
        instrumentor.uninstrument()


def instrument_fastapi(app: FastAPI, provider: TracerProvider) -> None:
    FastAPIInstrumentor.instrument_app(
        app, tracer_provider=provider, excluded_urls=EXCLUDED_URLS, server_request_hook=server_request_hook
    )


def setup_telemetry(service: str) -> TracerProvider | None:
    """Called once at process start. Returns None when tracing is off (tests, or OTEL_ENABLED=false)."""
    if not get_settings().otel_enabled:
        return None
    provider = build_provider(service)
    trace.set_tracer_provider(provider)
    instrument_libraries(provider)
    return provider


def current_trace_ids() -> dict[str, Any]:
    """`trace_id` / `span_id` of the active span as W3C hex strings, or {} outside a span."""
    context = trace.get_current_span().get_span_context()
    if not context.is_valid:
        return {}
    return {"trace_id": format(context.trace_id, "032x"), "span_id": format(context.span_id, "016x")}
