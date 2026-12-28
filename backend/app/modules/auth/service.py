"""Auth flows (PRD F2, BR-A1 to BR-A8, BR-A10; ARCHITECTURE 8 and 11; DB_DESIGN 5.3).

Slow work (Argon2) always happens OUTSIDE a database transaction, so no row lock is held while hashing.
The steps that touch tokens lock the user row first (repository.lock_user) and re-check what was verified.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import structlog
from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import Actor, run_as, user_transaction
from app.core.errors import ProblemError, ProblemType
from app.core.ratelimit import LOGIN, LOGIN_IP, SIGNUP, RateLimiter, email_ip_id
from app.core.security import hash_password, hash_token, verify_password
from app.core.tokens import ACCESS_TOKEN_TTL, Role, create_access_token
from app.modules.auth import repository
from app.modules.auth.passwords import check_new_password
from app.modules.auth.rotation import Rejected, Rotated, rotate_refresh_token
from app.modules.auth.tokens_store import issue_refresh_token

log = structlog.get_logger()

GENERIC_LOGIN_ERROR = "Wrong email or password."  # BR-A5: the same for a wrong email and a wrong password
SESSION_ENDED = "Your session has ended. Log in again."
DISABLED = "This account is disabled."
EMAIL_TAKEN = "An account with this email already exists."
WRONG_PASSWORD = "Your current password is wrong."  # noqa: S105 - a message


def blacklist_key(token_hash: bytes) -> str:
    return f"bl:refresh:{token_hash.hex()}"  # ARCHITECTURE 7 (BR-A4)


@dataclass(frozen=True, slots=True)
class IssuedSession:
    access_token: str
    refresh_token: str  # raw value, goes only into the httpOnly cookie

    @property
    def expires_in(self) -> int:
        return int(ACCESS_TOKEN_TTL.total_seconds())


def _session(user_id: uuid.UUID, role: str, refresh_token: str) -> IssuedSession:
    checked_role: Role = "admin" if role == "admin" else "user"
    return IssuedSession(create_access_token(user_id, checked_role), refresh_token)


def disabled() -> ProblemError:
    return ProblemError(403, ProblemType.ACCOUNT_DISABLED, DISABLED)


def session_ended() -> ProblemError:
    return ProblemError(401, detail=SESSION_ENDED)


def email_taken_or(exc: IntegrityError) -> Exception:
    """RLS hides other users' rows, so "taken" can only come from the unique index (DB_DESIGN 5.3)."""
    constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
    if constraint == "users_email_lower_key":
        return ProblemError(409, ProblemType.EMAIL_TAKEN, EMAIL_TAKEN)
    return exc


async def signup(
    maker: async_sessionmaker[AsyncSession], redis: Redis, *, email: str, password: str, ip: str
) -> IssuedSession:
    await RateLimiter(redis).consume(SIGNUP, ip)  # BR-A5: 5 per IP per hour
    check_new_password(password)  # BR-A1
    password_hash = await hash_password(password)
    user_id = uuid.uuid7()  # DB_DESIGN 5.3: made in the app, set as app.user_id before the INSERT

    async def work(session: AsyncSession) -> str:
        await repository.insert_user(session, user_id, email, password_hash)
        return await issue_refresh_token(session, user_id)

    try:
        refresh = await run_as(Actor(user_id), work, sessionmaker=maker)
    except IntegrityError as exc:
        raise email_taken_or(exc) from None
    log.info("auth.signup", user_id=str(user_id))
    return _session(user_id, "user", refresh)


async def create_admin(maker: async_sessionmaker[AsyncSession], *, email: str, password: str) -> uuid.UUID:
    """BR-A9, for the command line only: no endpoint calls this. An existing account is never turned into an
    admin, because an admin has no money data (BR-A10)."""
    check_new_password(password)  # BR-A1
    password_hash = await hash_password(password)
    user_id = uuid.uuid7()

    async def work(session: AsyncSession) -> None:
        await repository.insert_user(session, user_id, email, password_hash, role="admin")

    try:
        await run_as(Actor(user_id, "admin"), work, sessionmaker=maker)
    except IntegrityError as exc:
        raise email_taken_or(exc) from None
    return user_id


async def login(
    maker: async_sessionmaker[AsyncSession], redis: Redis, *, email: str, password: str, ip: str
) -> IssuedSession:
    limiter = RateLimiter(redis)
    who = email_ip_id(email, ip)
    await limiter.check(LOGIN, who)  # 6th failed try in 15 min → 429 (BR-A5)
    await limiter.check(LOGIN_IP, ip)  # 21st failed try from one IP → 429

    async with maker() as session, session.begin():
        found = await repository.login_lookup(session, email)  # definer function: no user set yet
    if not await verify_password(password, found.password_hash if found else None):
        await limiter.hit(LOGIN, who)
        await limiter.hit(LOGIN_IP, ip)
        log.info("auth.login_failed")
        raise ProblemError(401, detail=GENERIC_LOGIN_ERROR)
    assert found is not None
    if not found.is_active:  # only after the right password (BR-A7)
        raise disabled()

    async def work(session: AsyncSession) -> tuple[str, str]:
        user = await repository.lock_user(session, found.id)
        if user is None or user.password_hash != found.password_hash:  # changed since we verified it
            raise ProblemError(401, detail=GENERIC_LOGIN_ERROR)
        if not user.is_active:
            raise disabled()
        await repository.touch_last_login(session, found.id)
        return await issue_refresh_token(session, found.id), user.role

    refresh, role = await run_as(Actor(found.id), work, sessionmaker=maker)
    log.info("auth.login", user_id=str(found.id), role=role)
    return _session(found.id, role, refresh)


async def refresh(maker: async_sessionmaker[AsyncSession], redis: Redis, raw: str | None) -> IssuedSession:
    """ARCHITECTURE 11 "Refresh". The CSRF header is checked by the router."""
    if not raw:
        raise session_ended()
    token_hash = hash_token(raw)
    if await redis.exists(blacklist_key(token_hash)):  # logged out (BR-A4)
        raise session_ended()
    async with maker() as session, session.begin():
        found = await repository.refresh_lookup(session, token_hash)
    if found is None or found.revoked_at is not None or found.expires_at <= datetime.now(UTC):
        raise session_ended()

    async def work(session: AsyncSession) -> Rotated | Rejected:
        return await rotate_refresh_token(session, token_hash=token_hash, user_id=found.user_id)

    # run_as commits when `work` returns, so a REUSED outcome's family revoke is saved before the 401
    outcome = await run_as(Actor(found.user_id), work, sessionmaker=maker)
    match outcome:
        case Rotated(refresh_token=new_refresh, role=role):
            return _session(found.user_id, role, new_refresh)
        case Rejected.DISABLED:
            raise disabled()
        case Rejected.REUSED:
            log.warning("auth.refresh_reuse", user_id=str(found.user_id), family_id=str(found.family_id))
            raise session_ended()
        case _:
            raise session_ended()


async def logout(maker: async_sessionmaker[AsyncSession], redis: Redis, raw: str | None) -> None:
    """BR-A4: the token goes on the Redis blacklist until it expires; `revoked_at` is the durable record. The
    whole session (family) ends. Logging out twice, or with no cookie, is not an error."""
    if not raw:
        return
    token_hash = hash_token(raw)
    async with maker() as session, session.begin():
        found = await repository.refresh_lookup(session, token_hash)
    if found is None:
        return
    seconds_left = int((found.expires_at - datetime.now(UTC)).total_seconds())
    if seconds_left > 0:
        await redis.set(blacklist_key(token_hash), "1", ex=seconds_left)

    async def work(session: AsyncSession) -> None:
        await repository.lock_user(session, found.user_id)
        await repository.revoke_family(session, found.family_id)

    await run_as(Actor(found.user_id), work, sessionmaker=maker)
    log.info("auth.logout", user_id=str(found.user_id))


async def change_password(
    maker: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    current_password: str,
    new_password: str,
    raw_refresh: str | None,
) -> None:
    """BR-A8 / BR-A10: both roles; every OTHER session is logged out, the one making the change stays."""
    check_new_password(new_password)
    async with user_transaction(actor, sessionmaker=maker) as session:
        verified_hash = await repository.read_password_hash(session, actor.user_id)
        keep = await repository.refresh_lookup(session, hash_token(raw_refresh)) if raw_refresh else None
    if not await verify_password(current_password, verified_hash):
        raise ProblemError(422, ProblemType.WRONG_PASSWORD, WRONG_PASSWORD)
    new_hash = await hash_password(new_password)
    keep_family = (
        keep.family_id if keep and keep.user_id == actor.user_id and keep.revoked_at is None else None
    )

    async def work(session: AsyncSession) -> int:
        user = await repository.lock_user(session, actor.user_id)
        if user is None or user.password_hash != verified_hash:  # changed by another request meanwhile
            raise ProblemError(422, ProblemType.WRONG_PASSWORD, WRONG_PASSWORD)
        await repository.set_password_hash(session, actor.user_id, new_hash)
        return await repository.revoke_user_tokens(session, actor.user_id, keep_family=keep_family)

    revoked = await run_as(actor, work, sessionmaker=maker)
    log.info("auth.password_changed", user_id=str(actor.user_id), sessions_ended=revoked)
