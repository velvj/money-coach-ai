"""Issuing refresh tokens (PRD BR-A2, BR-A3; ADR-0008): an opaque random string, only its SHA-256 stored."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_token, new_opaque_token
from app.modules.auth import repository

REFRESH_TOKEN_TTL = timedelta(days=7)  # BR-A2


async def issue_refresh_token(
    session: AsyncSession, user_id: uuid.UUID, family_id: uuid.UUID | None = None
) -> str:
    """Store a new token for the user and return the raw value (it is never stored). A login starts a new
    family (one per session); a rotation passes the family on, so reuse can revoke the whole chain."""
    raw = new_opaque_token()
    await repository.insert_refresh_token(
        session,
        user_id,
        family_id or uuid.uuid7(),
        hash_token(raw),
        datetime.now(UTC) + REFRESH_TOKEN_TTL,
    )
    return raw
