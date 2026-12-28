"""Request dependencies for who is asking (PRD BR-A6, BR-A7; ARCHITECTURE 4 and 7).

- `get_current_user`: verifies the Bearer access token (`core/tokens.py`), then checks the account is still
  active. The flag is cached in Redis as `user:active:{id}` for 60 s (ARCHITECTURE 7); an admin's
  disable/enable deletes it (F16), so the change applies at the user's next request. A disabled user gets
  403 `account-disabled`, so the client shows the disabled page, not the session-ended page (BR-A7).
- `require_user`: role `user` and onboarding done, else 409 `onboarding-required` (ARCHITECTURE 8).
- `require_admin`: role `admin` from the token, else 403 (BR-A6).
The user ID always comes from the verified token, never from the request body (BR-A6).
"""

from typing import Annotated

import structlog
from fastapi import Depends, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import Actor, get_sessionmaker, user_transaction
from app.core.errors import ProblemError, ProblemType
from app.core.redis import get_redis
from app.core.tokens import InvalidTokenError, decode_access_token
from app.modules.auth import repository

log = structlog.get_logger()

ACTIVE_FLAG_TTL_S = 60  # BR-A7

SessionMakerDep = Annotated[async_sessionmaker[AsyncSession], Depends(get_sessionmaker)]
RedisDep = Annotated[Redis, Depends(get_redis)]


def active_flag_key(user_id: object) -> str:
    return f"user:active:{user_id}"


def _unauthorized() -> ProblemError:
    return ProblemError(401, detail="Log in to continue.", headers={"WWW-Authenticate": "Bearer"})


def _bearer(request: Request) -> str:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise _unauthorized()
    return token.strip()


async def _is_active(actor: Actor, maker: async_sessionmaker[AsyncSession], redis: Redis) -> bool | None:
    """True / False, or None when the user no longer exists. Redis down → read the database every time."""
    key = active_flag_key(actor.user_id)
    try:
        cached = await redis.get(key)
    except RedisError:
        cached = None
        log.warning("auth.active_flag_cache_unavailable")
    if cached is not None:
        return cached == "1"
    async with user_transaction(actor, sessionmaker=maker) as session:
        active = await repository.read_is_active(session, actor.user_id)
    if active is not None:
        try:
            await redis.set(key, "1" if active else "0", ex=ACTIVE_FLAG_TTL_S)
        except RedisError:
            pass
    return active


async def get_current_user(request: Request, maker: SessionMakerDep, redis: RedisDep) -> Actor:
    try:
        claims = decode_access_token(_bearer(request))
    except InvalidTokenError:
        raise _unauthorized() from None
    actor = Actor(claims.user_id, claims.role)
    active = await _is_active(actor, maker, redis)
    if active is None:  # the account was deleted
        raise _unauthorized()
    if not active:
        raise ProblemError(403, ProblemType.ACCOUNT_DISABLED, "This account is disabled.")
    return actor


CurrentUser = Annotated[Actor, Depends(get_current_user)]


async def require_user(actor: CurrentUser, maker: SessionMakerDep) -> Actor:
    if actor.role != "user":
        raise ProblemError(403, detail="This page is for user accounts.")
    async with user_transaction(actor, sessionmaker=maker) as session:
        onboarded = await repository.read_onboarded(session, actor.user_id)
    if not onboarded:
        raise ProblemError(409, ProblemType.ONBOARDING_REQUIRED, "Finish setting up your account first.")
    return actor


async def require_admin(actor: CurrentUser) -> Actor:
    if actor.role != "admin":
        raise ProblemError(403, detail="Admins only.")
    return actor


UserDep = Annotated[Actor, Depends(require_user)]
AdminDep = Annotated[Actor, Depends(require_admin)]
