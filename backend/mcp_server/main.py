"""Internal MCP tool server. The tools, the `mcp` library and user-context JWT checks arrive in M4
(ARCHITECTURE section 4, PRD F13). F1: a Starlette app with /health, so Compose can start and check it.

Tracing (ADR-0006): server spans through the ASGI middleware, so a call from the api (httpx sends
`traceparent`) continues the same trace here.
"""

from opentelemetry.instrumentation.asgi import OpenTelemetryMiddleware
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.core.logging import configure_logging
from app.core.settings import get_settings
from app.core.telemetry import EXCLUDED_URLS, server_request_hook, setup_telemetry

configure_logging(get_settings().log_level)
provider = setup_telemetry("mcp")


async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


app = Starlette(routes=[Route("/health", health)])
if provider is not None:
    app.add_middleware(
        OpenTelemetryMiddleware,
        excluded_urls=EXCLUDED_URLS,
        tracer_provider=provider,
        server_request_hook=server_request_hook,
    )
