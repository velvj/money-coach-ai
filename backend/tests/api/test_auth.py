"""PRD F2 acceptance tests through HTTP (ARCHITECTURE 13: httpx ASGI client against the test database).

Each test uses its own client IP and emails, so the Redis rate-limit counters never collide between tests.
Probe routes stand in for the user, admin and money endpoints that later bricks add.
"""

import asyncio
import secrets
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from http.cookies import SimpleCookie

import jwt
import pytest
from fastapi import APIRouter, FastAPI
from httpx import ASGITransport, AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.db import Actor, get_sessionmaker
from app.core.deps import AdminDep, CurrentUser, UserDep, active_flag_key
from app.core.errors import PROBLEM_JSON, install_error_handlers
from app.core.redis import get_redis
from app.core.request_id import install_request_id
from app.core.security import hash_password
from app.core.settings import get_settings
from app.modules.auth.router import COOKIE_PATH, REFRESH_COOKIE
from app.modules.auth.router import router as auth_router
from tests.db.conftest import connect

PASSWORD = "plum-kettle-orbit-41"  # noqa: S105 - test data
NEW_PASSWORD = "violet-anchor-drum-77"  # noqa: S105 - test data
CSRF = {"X-Requested-With": "XMLHttpRequest"}


# --- fixtures --------------------------------------------------------------------------------------------


@pytest.fixture
async def maker() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool, hide_parameters=True)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    client = Redis.from_url(get_settings().redis_url, decode_responses=True)
    yield client
    await client.aclose()


@pytest.fixture
def app(maker: async_sessionmaker[AsyncSession], redis: Redis) -> FastAPI:
    """The same wiring as app/main.py, plus probe routes for the three access levels."""
    application = FastAPI(telemetry={"tracing": False, "metrics": False, "logs": False})
    install_error_handlers(application)
    install_request_id(application)
    probes = APIRouter(prefix="/probe")

    @probes.get("/me")
    async def me(actor: CurrentUser) -> dict[str, str]:
        return {"user_id": str(actor.user_id), "role": actor.role}

    @probes.get("/admin")
    async def admin_only(actor: AdminDep) -> dict[str, str]:
        return {"ok": "admin"}

    @probes.get("/money")
    async def money(actor: UserDep) -> dict[str, str]:
        return {"ok": "user"}

    api = APIRouter(prefix="/api/v1")
    api.include_router(auth_router)
    api.include_router(probes)
    application.include_router(api)
    application.dependency_overrides[get_sessionmaker] = lambda: maker
    application.dependency_overrides[get_redis] = lambda: redis
    return application


@pytest.fixture
def ip() -> str:
    return f"10.{secrets.randbelow(256)}.{secrets.randbelow(256)}.{1 + secrets.randbelow(254)}"


@pytest.fixture
async def client(app: FastAPI, ip: str) -> AsyncIterator[AsyncClient]:
    # http, not https: the client then never sends the Secure refresh cookie on its own, so each test passes
    # exactly the cookie it means (a browser sends it by itself, which change_password relies on)
    transport = ASGITransport(app=app, client=(ip, 50000))
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def emails() -> Iterator[Callable[[], str]]:
    made: list[str] = []

    def _new() -> str:
        email = f"auth-{uuid.uuid7()}@test.local"
        made.append(email)
        return email

    yield _new
    with connect("mc_owner") as conn:
        conn.execute("DELETE FROM auth.users WHERE lower(email) = ANY(%s)", ([e.lower() for e in made],))


def refresh_cookie(response: Response) -> str:
    jar = SimpleCookie()
    jar.load(response.headers["set-cookie"])
    return jar[REFRESH_COOKIE].value


async def signup(client: AsyncClient, email: str, password: str = PASSWORD) -> Response:
    return await client.post("/api/v1/auth/signup", json={"email": email, "password": password})


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> Response:
    return await client.post("/api/v1/auth/login", json={"email": email, "password": password})


async def do_refresh(client: AsyncClient, cookie: str, headers: dict[str, str] = CSRF) -> Response:
    return await client.post(
        "/api/v1/auth/refresh", headers={**headers, "Cookie": f"{REFRESH_COOKIE}={cookie}"}
    )


def bearer(response: Response) -> dict[str, str]:
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def set_active(email: str, active: bool) -> None:
    with connect("mc_owner") as conn, conn.transaction():
        conn.execute("SELECT set_config('app.role', 'admin', true)")  # users_guard allows only admins
        conn.execute("UPDATE auth.users SET is_active = %s WHERE lower(email) = lower(%s)", (active, email))


async def make_admin(email: str) -> None:
    password_hash = await hash_password(PASSWORD)
    with connect("mc_owner") as conn, conn.transaction():
        conn.execute("SELECT set_config('app.role', 'admin', true)")
        conn.execute(
            "INSERT INTO auth.users (id, email, password_hash, role) VALUES (%s, %s, %s, 'admin')",
            (uuid.uuid7(), email, password_hash),
        )


# --- sign-up (BR-A1, BR-A2, J1) --------------------------------------------------------------------------


async def test_signup_logs_in_at_once(client: AsyncClient, emails: Callable[[], str]) -> None:
    r = await signup(client, emails())
    assert r.status_code == 201
    body = r.json()
    assert set(body) == {"access_token", "token_type", "expires_in"} and body["expires_in"] == 900
    assert r.headers["cache-control"] == "no-store"
    claims = jwt.decode(body["access_token"], options={"verify_signature": False})
    assert claims["role"] == "user" and claims["typ"] == "access"

    cookie = r.headers["set-cookie"]
    assert f"{REFRESH_COOKIE}=" in cookie and f"Path={COOKIE_PATH}" in cookie
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=strict" in cookie
    assert "Max-Age=604800" in cookie  # 7 days (BR-A2)
    assert refresh_cookie(r) not in r.text  # the refresh token is never in the body


async def test_duplicate_email_ignoring_case(client: AsyncClient, emails: Callable[[], str]) -> None:
    email = emails()
    assert (await signup(client, email)).status_code == 201
    r = await signup(client, email.upper())
    assert r.status_code == 409
    assert r.headers["content-type"] == PROBLEM_JSON and r.json()["type"] == "/problems/email-taken"


async def test_short_password_is_refused(client: AsyncClient, emails: Callable[[], str]) -> None:
    r = await signup(client, emails(), "short9")
    assert r.status_code == 422
    assert "short9" not in r.text  # the password is never echoed back


@pytest.mark.parametrize("password", ["1234567890", "QwertyUIOP"])
async def test_common_password_refused_at_signup(
    client: AsyncClient, emails: Callable[[], str], password: str
) -> None:
    r = await signup(client, emails(), password)
    assert r.status_code == 422
    assert r.json()["type"] == "/problems/password-too-common"
    assert r.json()["detail"] == "This password is too common. Choose another one."


async def test_sixth_signup_from_one_ip_is_429(client: AsyncClient, emails: Callable[[], str]) -> None:
    for _ in range(5):
        assert (await signup(client, emails())).status_code == 201
    r = await signup(client, emails())
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


# --- login (BR-A5, BR-A7, BR-A10) ------------------------------------------------------------------------


async def test_login(client: AsyncClient, emails: Callable[[], str]) -> None:
    email = emails()
    await signup(client, email)
    r = await login(client, email.upper())  # email case is ignored
    assert r.status_code == 200 and refresh_cookie(r)
    assert (await client.get("/api/v1/probe/me", headers=bearer(r))).json()["role"] == "user"


async def test_wrong_password_and_wrong_email_get_the_same_answer(
    client: AsyncClient, emails: Callable[[], str]
) -> None:
    email = emails()
    await signup(client, email)
    wrong_password = await login(client, email, "not-the-password-1")
    wrong_email = await login(client, emails(), PASSWORD)
    assert wrong_password.status_code == wrong_email.status_code == 401
    assert wrong_password.json()["detail"] == wrong_email.json()["detail"] == "Wrong email or password."


async def test_sixth_failed_try_is_429_even_with_the_right_password(
    client: AsyncClient, emails: Callable[[], str]
) -> None:
    email = emails()
    await signup(client, email)
    for _ in range(5):
        assert (await login(client, email, "not-the-password-1")).status_code == 401
    r = await login(client, email)  # right password, but the limit is reached
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
    assert r.json()["retry_after"] == int(r.headers["retry-after"])


async def test_twenty_first_failed_login_from_one_ip_is_429(
    client: AsyncClient, emails: Callable[[], str]
) -> None:
    for _ in range(20):  # one try each on 20 different emails: the email + IP limit never fires
        assert (await login(client, emails(), "not-the-password-1")).status_code == 401
    assert (await login(client, emails(), "not-the-password-1")).status_code == 429


async def test_disabled_account(client: AsyncClient, emails: Callable[[], str], redis: Redis) -> None:
    email = emails()
    first = await signup(client, email)
    set_active(email, False)

    wrong = await login(client, email, "not-the-password-1")
    assert (
        wrong.status_code == 401 and wrong.json()["detail"] == "Wrong email or password."
    )  # reveals nothing
    right = await login(client, email)
    assert right.status_code == 403 and right.json()["type"] == "/problems/account-disabled"
    refreshed = await do_refresh(client, refresh_cookie(first))
    assert refreshed.status_code == 403 and refreshed.json()["type"] == "/problems/account-disabled"

    me_id = jwt.decode(first.json()["access_token"], options={"verify_signature": False})["sub"]
    await redis.delete(active_flag_key(me_id))  # what the admin's disable does (F16)
    blocked = await client.get("/api/v1/probe/me", headers=bearer(first))
    assert blocked.status_code == 403 and blocked.json()["type"] == "/problems/account-disabled"


async def test_admin_login(client: AsyncClient, emails: Callable[[], str]) -> None:
    email = emails()
    await make_admin(email)
    r = await login(client, email)
    assert r.status_code == 200
    claims = jwt.decode(r.json()["access_token"], options={"verify_signature": False})
    assert claims["role"] == "admin"  # the client routes admins to /admin/users, never onboarding (BR-A10)
    assert (await client.get("/api/v1/probe/admin", headers=bearer(r))).status_code == 200
    assert (await client.get("/api/v1/probe/money", headers=bearer(r))).status_code == 403


# --- roles and onboarding (BR-A6) ------------------------------------------------------------------------


async def test_user_cannot_reach_admin_routes(client: AsyncClient, emails: Callable[[], str]) -> None:
    r = await signup(client, emails())
    assert (await client.get("/api/v1/probe/admin", headers=bearer(r))).status_code == 403


async def test_money_routes_need_onboarding(client: AsyncClient, emails: Callable[[], str]) -> None:
    r = await signup(client, emails())
    money = await client.get("/api/v1/probe/money", headers=bearer(r))
    assert money.status_code == 409 and money.json()["type"] == "/problems/onboarding-required"


@pytest.mark.parametrize("header", [None, "Bearer", "Bearer not-a-jwt", "Basic abc"])
async def test_bad_or_missing_token_is_401(client: AsyncClient, header: str | None) -> None:
    r = await client.get("/api/v1/probe/me", headers={"Authorization": header} if header else {})
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"


# --- refresh rotation (BR-A3) ----------------------------------------------------------------------------


async def test_refresh_rotates(client: AsyncClient, emails: Callable[[], str]) -> None:
    first = await signup(client, emails())
    old = refresh_cookie(first)
    r = await do_refresh(client, old)
    assert r.status_code == 200 and r.json()["access_token"]
    assert refresh_cookie(r) != old


async def test_refresh_needs_the_csrf_header(client: AsyncClient, emails: Callable[[], str]) -> None:
    first = await signup(client, emails())
    assert (await do_refresh(client, refresh_cookie(first), headers={})).status_code == 403


async def test_refresh_reuse_revokes_the_session(client: AsyncClient, emails: Callable[[], str]) -> None:
    first = await signup(client, emails())
    old = refresh_cookie(first)
    newer = refresh_cookie(await do_refresh(client, old))
    reused = await do_refresh(client, old)  # a thief replays the old token
    assert reused.status_code == 401
    assert f"{REFRESH_COOKIE}=" in reused.headers["set-cookie"]  # the dead cookie is cleared
    assert (await do_refresh(client, newer)).status_code == 401  # the whole family is revoked


async def test_refresh_without_cookie_is_401(client: AsyncClient) -> None:
    r = await client.post("/api/v1/auth/refresh", headers=CSRF)
    assert r.status_code == 401


# --- logout (BR-A4) --------------------------------------------------------------------------------------


async def test_logout_kills_the_refresh_token(
    client: AsyncClient, emails: Callable[[], str], redis: Redis
) -> None:
    first = await signup(client, emails())
    cookie = refresh_cookie(first)
    r = await client.post("/api/v1/auth/logout", headers={**CSRF, "Cookie": f"{REFRESH_COOKIE}={cookie}"})
    assert r.status_code == 204
    assert f'{REFRESH_COOKIE}=""' in r.headers["set-cookie"] and "Max-Age=0" in r.headers["set-cookie"]
    assert (await do_refresh(client, cookie)).status_code == 401
    blacklisted = [k async for k in redis.scan_iter("bl:refresh:*")]
    assert blacklisted  # BR-A4: kept until the token would have expired


async def test_logout_twice_is_fine(client: AsyncClient) -> None:
    r = await client.post("/api/v1/auth/logout", headers=CSRF)
    assert r.status_code == 204


# --- password change (BR-A1, BR-A8, BR-A10) --------------------------------------------------------------


async def test_password_change_logs_out_other_sessions(
    client: AsyncClient, emails: Callable[[], str]
) -> None:
    email = emails()
    laptop = await signup(client, email)
    phone = await login(client, email)
    r = await client.post(
        "/api/v1/auth/password",
        headers={**bearer(laptop), "Cookie": f"{REFRESH_COOKIE}={refresh_cookie(laptop)}"},
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert r.status_code == 204
    assert (await do_refresh(client, refresh_cookie(phone))).status_code == 401  # other session ended
    assert (await do_refresh(client, refresh_cookie(laptop))).status_code == 200  # this one stays
    assert (await login(client, email, PASSWORD)).status_code == 401
    assert (await login(client, email, NEW_PASSWORD)).status_code == 200


async def test_password_change_refuses_common_and_wrong_current(
    client: AsyncClient, emails: Callable[[], str]
) -> None:
    me = await signup(client, emails())
    common = await client.post(
        "/api/v1/auth/password",
        headers=bearer(me),
        json={"current_password": PASSWORD, "new_password": "1q2w3e4r5t"},
    )
    assert common.status_code == 422 and common.json()["type"] == "/problems/password-too-common"
    wrong = await client.post(
        "/api/v1/auth/password",
        headers=bearer(me),
        json={"current_password": "not-the-password-1", "new_password": NEW_PASSWORD},
    )
    assert wrong.status_code == 422 and wrong.json()["type"] == "/problems/wrong-password"


async def test_admin_can_change_own_password(client: AsyncClient, emails: Callable[[], str]) -> None:
    email = emails()
    await make_admin(email)
    r = await client.post(
        "/api/v1/auth/password",
        headers=bearer(await login(client, email)),
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert r.status_code == 204


def test_actor_type_is_shared() -> None:
    assert Actor(uuid.uuid7()).role == "user"


async def test_password_change_racing_a_refresh_leaves_no_valid_token(
    client: AsyncClient, emails: Callable[[], str]
) -> None:
    """ARCHITECTURE 13: both lock the user row first, so whichever runs second sees the other's work."""
    email = emails()
    laptop = await signup(client, email)
    phone = await login(client, email)
    change = client.post(
        "/api/v1/auth/password",
        headers=bearer(laptop),  # no cookie: every session ends, including any token the refresh makes
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    refreshed, changed = await asyncio.gather(do_refresh(client, refresh_cookie(phone)), change)
    assert changed.status_code == 204
    if refreshed.status_code == 200:  # the refresh won the race: its new token must be revoked too
        assert (await do_refresh(client, refresh_cookie(refreshed))).status_code == 401
    else:
        assert refreshed.status_code == 401
