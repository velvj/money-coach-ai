"""/api/v1/auth endpoints (ARCHITECTURE 8; PRD F2).

The refresh token lives only in an httpOnly, Secure, SameSite=Strict cookie (BR-A2), scoped to /api/v1/auth so
no other request carries it. The two endpoints that act on the cookie alone (refresh, logout) also need the
custom header `X-Requested-With: XMLHttpRequest` (ARCHITECTURE 11 "CSRF on refresh"): a cross-site form or
link can't set a custom header, and SameSite=Strict already keeps the cookie off cross-site requests.
"""

from typing import Annotated

from fastapi import APIRouter, Cookie, Header, Request, Response, status

from app.core.deps import CurrentUser, RedisDep, SessionMakerDep
from app.core.errors import ProblemError
from app.modules.auth import service
from app.modules.auth.schemas import LoginIn, PasswordChangeIn, SignupIn, TokenOut
from app.modules.auth.tokens_store import REFRESH_TOKEN_TTL

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "mc_refresh"
COOKIE_PATH = "/api/v1/auth"
CSRF_HEADER = "X-Requested-With"
CSRF_VALUE = "XMLHttpRequest"

# Not in the schema: the browser sends the httpOnly cookie by itself; no client code can or should pass it
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE, include_in_schema=False)]
CsrfHeader = Annotated[str | None, Header(alias=CSRF_HEADER)]


def _client_ip(request: Request) -> str:
    # Phase 1 has no proxy in front of the API. Phase 2 must read the platform's forwarded address instead.
    return request.client.host if request.client else "unknown"


def _require_csrf(value: str | None) -> None:
    if value != CSRF_VALUE:
        raise ProblemError(403, detail=f"Missing {CSRF_HEADER} header.")


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=int(REFRESH_TOKEN_TTL.total_seconds()),
        path=COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH, httponly=True, secure=True, samesite="strict")


def _answer(response: Response, issued: service.IssuedSession) -> TokenOut:
    _set_refresh_cookie(response, issued.refresh_token)
    response.headers["Cache-Control"] = "no-store"  # tokens must never be cached
    return TokenOut(access_token=issued.access_token, expires_in=issued.expires_in)


@router.post("/signup", status_code=status.HTTP_201_CREATED)
async def signup(
    body: SignupIn, request: Request, response: Response, maker: SessionMakerDep, redis: RedisDep
) -> TokenOut:
    """Create an account and log in at once (journey J1: sign up → auto-login → onboarding)."""
    issued = await service.signup(
        maker, redis, email=body.email, password=body.password, ip=_client_ip(request)
    )
    return _answer(response, issued)


@router.post("/login")
async def login(
    body: LoginIn, request: Request, response: Response, maker: SessionMakerDep, redis: RedisDep
) -> TokenOut:
    issued = await service.login(
        maker, redis, email=body.email, password=body.password, ip=_client_ip(request)
    )
    return _answer(response, issued)


@router.post("/refresh")
async def refresh(
    response: Response,
    maker: SessionMakerDep,
    redis: RedisDep,
    cookie: RefreshCookie = None,
    csrf: CsrfHeader = None,
) -> TokenOut:
    _require_csrf(csrf)
    try:
        issued = await service.refresh(maker, redis, cookie)
    except ProblemError as exc:
        if exc.status == 401:
            exc.headers = {"Set-Cookie": _expired_cookie_header()}
        raise
    return _answer(response, issued)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    maker: SessionMakerDep,
    redis: RedisDep,
    cookie: RefreshCookie = None,
    csrf: CsrfHeader = None,
) -> None:
    _require_csrf(csrf)
    await service.logout(maker, redis, cookie)
    _clear_refresh_cookie(response)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    body: PasswordChangeIn, actor: CurrentUser, maker: SessionMakerDep, cookie: RefreshCookie = None
) -> None:
    """Both roles (BR-A10). Other sessions are logged out (BR-A8); this one keeps its cookie."""
    await service.change_password(
        maker,
        actor,
        current_password=body.current_password,
        new_password=body.new_password,
        raw_refresh=cookie,
    )


def _expired_cookie_header() -> str:
    """A dead refresh cookie is cleared on the 401, so the browser stops sending it."""
    probe = Response()
    _clear_refresh_cookie(probe)
    return probe.headers["set-cookie"]
