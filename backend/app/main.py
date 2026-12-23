"""FastAPI entry point. Feature routers are added under /api/v1 as each feature is built."""

import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import FastAPI, Request, Response

from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.core.settings import get_settings

settings = get_settings()
configure_logging(settings.log_level)
log = structlog.get_logger()

app = FastAPI(title="Money Coach API", version="0.1.0")
install_error_handlers(app)


@app.middleware("http")
async def request_id(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    # Until F18 adds OpenTelemetry, request_id is a random ID per request.
    request.state.request_id = uuid.uuid4().hex
    structlog.contextvars.bind_contextvars(request_id=request.state.request_id)
    try:
        return await call_next(request)
    finally:
        structlog.contextvars.clear_contextvars()


@app.get("/health", tags=["ops"])
async def health() -> dict[str, str]:
    """Liveness only: the process is up (PRD F1). Readiness of Postgres, Redis and Kafka is /ready (F18)."""
    return {"status": "ok"}
