"""`request_id` = the OpenTelemetry trace ID (ADR-0006; PRD F18; ARCHITECTURE 8).

Every RFC 9457 error carries `request_id`, and every log line of the request carries it too. With tracing
on it is the trace ID, so a user who quotes it leads straight to the trace in Jaeger. With tracing off
(tests, OTEL_ENABLED=false) it falls back to a random ID, so errors still have one.
"""

import uuid

import structlog
from starlette.applications import Starlette
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.telemetry import current_trace_ids


class RequestIdMiddleware:
    """Pure ASGI middleware (no BaseHTTPMiddleware task hop), so it runs inside the request's span."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = current_trace_ids().get("trace_id") or uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        with structlog.contextvars.bound_contextvars(request_id=request_id):
            await self.app(scope, receive, send)


def install_request_id(app: Starlette) -> None:
    app.add_middleware(RequestIdMiddleware)
