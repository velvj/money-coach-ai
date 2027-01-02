"""FastAPI entry point. Feature routers are added under /api/v1 as each feature is built."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute

from app.core.deps import RedisDep, SessionMakerDep
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.core.readiness import Readiness, check_readiness
from app.core.request_id import install_request_id
from app.core.settings import get_settings
from app.core.telemetry import instrument_fastapi, setup_telemetry
from app.modules.auth.router import router as auth_router
from app.modules.transactions.router import router as transactions_router

settings = get_settings()
configure_logging(settings.log_level)
log = structlog.get_logger()
provider = setup_telemetry("api")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    if provider is not None:
        provider.shutdown()  # flush the last spans to Jaeger


def operation_id(route: APIRoute) -> str:
    """The endpoint function's name, so the generated frontend hooks read `useLoginMutation`, not
    `useLoginApiV1AuthLoginPostMutation`. Names must stay unique (tests/unit/test_openapi.py checks)."""
    return route.name


app = FastAPI(
    title="Money Coach API",
    version="0.1.0",
    lifespan=lifespan,
    generate_unique_id_function=operation_id,
    # ADR-0006 uses the OpenTelemetry contrib instrumentation; FastAPI's own telemetry stays off
    telemetry={"tracing": False, "metrics": False, "logs": False},
)
install_error_handlers(app)
install_request_id(app)

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(auth_router)
api_v1.include_router(transactions_router)
app.include_router(api_v1)

if provider is not None:
    instrument_fastapi(app, provider)


@app.get("/health", tags=["ops"])
async def health() -> dict[str, str]:
    """Liveness only: the process is up (PRD F1). Compose's health check calls this one."""
    return {"status": "ok"}


@app.get("/ready", tags=["ops"])
async def ready(maker: SessionMakerDep, redis: RedisDep) -> Readiness:
    """200 when Postgres, Redis and Kafka answer, else 503; also reports the outbox backlog (PRD F18)."""
    return await check_readiness(maker, redis, settings.kafka_bootstrap)
