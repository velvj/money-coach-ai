"""Errors as RFC 9457 problem details (`application/problem+json`, ARCHITECTURE section 8).

Every error answer carries `request_id`. F18 makes it the OpenTelemetry trace ID; until then it is
a random ID per request, set by the middleware in main.py.

Problem types: the client tells errors with the same status apart by `type` (for example a role 403 vs
`account-disabled`, ARCHITECTURE 8). Each type is `/problems/<name>`. RFC 9457 3.1.1 allows a relative URI
and asks that it carry the full path; it recommends an absolute URI "when possible", which needs a public
domain, so that can follow in Phase 2. Plain HTTP errors keep the default `about:blank`.
"""

from enum import StrEnum
from http import HTTPStatus
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = structlog.get_logger()

PROBLEM_JSON = "application/problem+json"
GENERIC_500 = "Something went wrong. Quote the request ID if you contact support."


class ProblemType(StrEnum):
    """Every named problem type, in one place (BUILD_PLAN 1.2). The value is the URI's last segment."""

    # auth (ARCHITECTURE 8; PRD BR-A1, BR-A7; screens S1, S2, S14)
    ACCOUNT_DISABLED = "account-disabled"  # 403
    EMAIL_TAKEN = "email-taken"  # 409 at sign-up
    PASSWORD_TOO_COMMON = "password-too-common"  # noqa: S105 - 422 (BR-A1)
    # 422, not 401, for a wrong current password on a change: a 401 would make the client try a token refresh
    WRONG_PASSWORD = "wrong-password"  # noqa: S105
    # money endpoints before onboarding (ARCHITECTURE 8)
    ONBOARDING_REQUIRED = "onboarding-required"  # 409
    # transactions (ARCHITECTURE 8)
    POSSIBLE_DUPLICATE = "possible-duplicate"  # 409, retry with ?confirm_duplicate=true
    # coach (ARCHITECTURE 8; PRD BR-G3)
    REPLY_IN_PROGRESS = "reply-in-progress"  # 409
    # edits (ARCHITECTURE 8, ADR-0012 D8)
    PRECONDITION_REQUIRED = "precondition-required"  # 428: If-Match missing
    VERSION_CONFLICT = "version-conflict"  # 412: the row changed since it was read
    # lists (ARCHITECTURE 8, LR1-LR4)
    INVALID_CURSOR = "invalid-cursor"  # 422
    # Idempotency-Key (IETF draft-ietf-httpapi-idempotency-key-header, error scenarios)
    IDEMPOTENCY_KEY_MISSING = "idempotency-key-missing"  # 400
    IDEMPOTENCY_KEY_REUSED = "idempotency-key-reused"  # 422: same key, different request
    IDEMPOTENCY_REQUEST_IN_PROGRESS = "idempotency-request-in-progress"  # 409: first request still running
    # busy database: lock timeout or deadlock, after one retry (ARCHITECTURE 8)
    DATABASE_BUSY = "database-busy"  # 503

    @property
    def uri(self) -> str:
        return f"/problems/{self.value}"


class ProblemError(Exception):
    """Raise anywhere in a request to answer with a problem document; the handler below renders it."""

    def __init__(
        self,
        status: int,
        type_: ProblemType | None = None,
        detail: str | None = None,
        *,
        headers: dict[str, str] | None = None,
        **extra: Any,
    ) -> None:
        super().__init__(detail or HTTPStatus(status).phrase)
        self.status = status
        self.type_ = type_
        self.detail = detail
        self.headers = headers
        self.extra = extra


def problem(
    request: Request,
    status: int,
    *,
    type_: ProblemType | str = "about:blank",
    detail: str | None = None,
    headers: dict[str, str] | None = None,
    **extra: Any,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": type_.uri if isinstance(type_, ProblemType) else type_,
        "title": HTTPStatus(status).phrase,
        "status": status,
        "instance": request.url.path,
        "request_id": getattr(request.state, "request_id", None),
    }
    if detail:
        body["detail"] = detail
    body.update(extra)
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON, headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ProblemError)
    async def _problem(request: Request, exc: ProblemError) -> JSONResponse:
        return problem(
            request,
            exc.status,
            type_=exc.type_ or "about:blank",
            detail=exc.detail,
            headers=exc.headers,
            **exc.extra,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return problem(
            request,
            exc.status_code,
            detail=str(exc.detail) if exc.detail else None,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return problem(request, 422, detail="The request is not valid.", errors=errors)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        # Never echo exception text: it could contain user data (BR-AD1). The log has the details, under the
        # same request_id (= trace ID) the user sees, so support can find both the log line and the trace.
        log.error(
            "request.unhandled_error",
            request_id=getattr(request.state, "request_id", None),
            method=request.method,
            route=request.url.path,
            error_type=type(exc).__name__,
            exc_info=exc,
        )
        return problem(request, 500, detail=GENERIC_500)
