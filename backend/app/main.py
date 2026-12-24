"""FastAPI entry point. Feature routers are added under /api/v1 as each feature is built."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import APIRouter, FastAPI

from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.core.request_id import install_request_id
from app.core.settings import get_settings
from app.core.telemetry import instrument_fastapi, setup_telemetry
from app.modules.auth.router import router as auth_router

settings = get_settings()
configure_logging(settings.log_level)
log = structlog.get_logger()
provider = setup_telemetry("api")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    if provider is not None:
        provider.shutdown()  # flush the last spans to Jaeger


app = FastAPI(
    title="Money Coach API",
    version="0.1.0",
    lifespan=lifespan,
    # ADR-0006 uses the OpenTelemetry contrib instrumentation; FastAPI's own telemetry stays off
    telemetry={"tracing": False, "metrics": False, "logs": False},
)
install_error_handlers(app)
install_request_id(app)

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(auth_router)
app.include_router(api_v1)

if provider is not None:
    instrument_fastapi(app, provider)


@app.get("/health", tags=["ops"])
async def health() -> dict[str, str]:
    """Liveness only: the process is up (PRD F1). Readiness of Postgres, Redis and Kafka is /ready (F18)."""
    return {"status": "ok"}
