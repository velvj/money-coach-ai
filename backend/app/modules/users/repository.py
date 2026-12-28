"""SQL for a user's own profile (DB_DESIGN 4.1). Runs as the user, under RLS."""

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def start_onboarding(
    session: AsyncSession, user_id: uuid.UUID, *, base_currency: str, display_currency: str | None = None
) -> bool:
    """Sets the currencies and `onboarded_at`. False if the user is already onboarded: it happens once, and
    the base currency never changes afterwards (PRD BR-S1). Run it before the template copy: it locks the
    user's row, so of two requests at the same time only one goes on."""
    done = await session.scalar(
        text(
            "UPDATE auth.users SET base_currency = :base, display_currency = :display, onboarded_at = now(),"
            " row_version = row_version + 1, updated_at = now()"
            " WHERE id = :uid AND onboarded_at IS NULL RETURNING id"
        ),
        {"base": base_currency, "display": display_currency, "uid": user_id},
    )
    return done is not None
