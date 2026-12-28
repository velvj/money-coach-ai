"""SQL for auth (DB_DESIGN 4.1, 5.3; ARCHITECTURE 11 "Refresh"). Plain SQL, so the locking is easy to read.

Before the user is known, lookups go through the two SECURITY DEFINER functions (`auth_api.login_lookup`,
`auth_api.refresh_lookup`), because RLS hides every user row until `app.user_id` is set. Everything after that
runs as the user, under RLS.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True, slots=True)
class LoginRow:
    id: uuid.UUID
    password_hash: str
    role: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class RefreshRow:
    id: uuid.UUID
    user_id: uuid.UUID
    family_id: uuid.UUID
    expires_at: datetime
    used_at: datetime | None
    revoked_at: datetime | None


@dataclass(frozen=True, slots=True)
class LockedUser:
    role: str
    is_active: bool
    password_hash: str


async def login_lookup(session: AsyncSession, email: str) -> LoginRow | None:
    row = (
        await session.execute(
            text("SELECT id, password_hash, role, is_active FROM auth_api.login_lookup(:email)"),
            {"email": email},
        )
    ).first()
    return LoginRow(*row) if row else None


async def refresh_lookup(session: AsyncSession, token_hash: bytes) -> RefreshRow | None:
    row = (
        await session.execute(
            text(
                "SELECT id, user_id, family_id, expires_at, used_at, revoked_at"
                " FROM auth_api.refresh_lookup(:h)"
            ),
            {"h": token_hash},
        )
    ).first()
    return RefreshRow(*row) if row else None


async def lock_user(session: AsyncSession, user_id: uuid.UUID) -> LockedUser | None:
    """ARCHITECTURE 11 step 3: login, refresh, logout, password change and every revoke take this lock first,
    so a refresh can't create a token that a concurrent revoke doesn't see. `NO KEY` so it doesn't wait for a
    running import (whose inserts take `FOR KEY SHARE` on the user row)."""
    row = (
        await session.execute(
            text("SELECT role, is_active, password_hash FROM auth.users WHERE id = :uid FOR NO KEY UPDATE"),
            {"uid": user_id},
        )
    ).first()
    return LockedUser(*row) if row else None


async def insert_user(
    session: AsyncSession, user_id: uuid.UUID, email: str, password_hash: str, *, role: str = "user"
) -> None:
    """DB_DESIGN 5.3 sign-up: the ID is made in the app and `app.user_id` is set before this INSERT, because
    the `users_signup` policy checks `id = current user`; only an admin session may write the role `admin`.
    The same transaction adds the data-version row."""
    await session.execute(
        text("INSERT INTO auth.users (id, email, password_hash, role) VALUES (:id, :email, :ph, :role)"),
        {"id": user_id, "email": email, "ph": password_hash, "role": role},
    )
    await session.execute(text("INSERT INTO money.data_versions (user_id) VALUES (:id)"), {"id": user_id})


async def touch_last_login(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(
        text("UPDATE auth.users SET last_login_at = now() WHERE id = :uid"), {"uid": user_id}
    )


async def set_password_hash(session: AsyncSession, user_id: uuid.UUID, password_hash: str) -> None:
    await session.execute(
        text(
            "UPDATE auth.users SET password_hash = :ph, row_version = row_version + 1, updated_at = now()"
            " WHERE id = :uid"
        ),
        {"ph": password_hash, "uid": user_id},
    )


async def read_password_hash(session: AsyncSession, user_id: uuid.UUID) -> str | None:
    value = await session.scalar(
        text("SELECT password_hash FROM auth.users WHERE id = :uid"), {"uid": user_id}
    )
    return str(value) if value is not None else None


async def read_is_active(session: AsyncSession, user_id: uuid.UUID) -> bool | None:
    value = await session.scalar(text("SELECT is_active FROM auth.users WHERE id = :uid"), {"uid": user_id})
    return bool(value) if value is not None else None


async def read_onboarded(session: AsyncSession, user_id: uuid.UUID) -> bool:
    value = await session.scalar(
        text("SELECT onboarded_at IS NOT NULL FROM auth.users WHERE id = :uid"), {"uid": user_id}
    )
    return bool(value)


async def insert_refresh_token(
    session: AsyncSession, user_id: uuid.UUID, family_id: uuid.UUID, token_hash: bytes, expires_at: datetime
) -> None:
    await session.execute(
        text(
            "INSERT INTO auth.refresh_tokens (user_id, family_id, token_hash, expires_at)"
            " VALUES (:uid, :fid, :h, :exp)"
        ),
        {"uid": user_id, "fid": family_id, "h": token_hash, "exp": expires_at},
    )


async def mark_used(session: AsyncSession, token_hash: bytes) -> uuid.UUID | None:
    """ARCHITECTURE 11 step 4, word for word: one atomic statement, so two concurrent refreshes can't both
    win. Returns the family ID when this call used the token; None if already used, revoked or expired."""
    family_id = await session.scalar(
        text(
            "UPDATE auth.refresh_tokens SET used_at = now()"
            " WHERE token_hash = :h AND used_at IS NULL AND revoked_at IS NULL AND expires_at > now()"
            " RETURNING family_id"
        ),
        {"h": token_hash},
    )
    return uuid.UUID(str(family_id)) if family_id is not None else None


async def read_token(session: AsyncSession, token_hash: bytes) -> RefreshRow | None:
    row = (
        await session.execute(
            text(
                "SELECT id, user_id, family_id, expires_at, used_at, revoked_at"
                " FROM auth.refresh_tokens WHERE token_hash = :h"
            ),
            {"h": token_hash},
        )
    ).first()
    return RefreshRow(*row) if row else None


async def revoke_family(session: AsyncSession, family_id: uuid.UUID) -> int:
    result = await session.execute(
        text(
            "UPDATE auth.refresh_tokens SET revoked_at = now() WHERE family_id = :fid AND revoked_at IS NULL"
        ),
        {"fid": family_id},
    )
    return int(getattr(result, "rowcount", 0))


async def revoke_user_tokens(
    session: AsyncSession, user_id: uuid.UUID, *, keep_family: uuid.UUID | None = None
) -> int:
    """BR-A8: a password change revokes every other session (`keep_family` = the one making the change)."""
    result = await session.execute(
        text(
            "UPDATE auth.refresh_tokens SET revoked_at = now()"
            " WHERE user_id = :uid AND revoked_at IS NULL"
            " AND (CAST(:keep AS uuid) IS NULL OR family_id <> CAST(:keep AS uuid))"
        ),
        {"uid": user_id, "keep": keep_family},
    )
    return int(getattr(result, "rowcount", 0))
