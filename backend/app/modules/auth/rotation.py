"""Refresh-token rotation with reuse detection (PRD BR-A3; ARCHITECTURE 11 "Refresh" steps 3-4).
OWNER'S HAND-WRITTEN PART.

The contract (tests/db/test_refresh_rotation.py checks every line). `rotate_refresh_token` runs inside the
caller's transaction, already set to this user (`app.user_id`), and:
1. Locks the user row first (`repository.lock_user`, FOR NO KEY UPDATE). No row → `INVALID`.
2. A disabled user → `DISABLED` (BR-A7), and nothing is changed.
3. Marks the presented token used with the ONE atomic statement `repository.mark_used`.
4. If that matched no row, reads the token again (`repository.read_token`):
   - `used_at` is set → this is REUSE: revoke the whole family (`repository.revoke_family`) and return
     `REUSED`. The caller COMMITS before answering 401, so the revoke sticks (theft detection).
   - otherwise (revoked, expired or unknown) → `INVALID`.
5. Otherwise issues a new refresh token in the SAME family (`issue_refresh_token`) and returns
   `Rotated` with the new raw token, the family ID and the user's current role (for the new access token).
It never raises for a bad token: the caller (service.refresh) turns the outcome into 401 / 403.

Check your work:  uv run pytest tests/db/test_refresh_rotation.py -v   (Docker must be running)
"""

import uuid
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth import repository
from app.modules.auth.tokens_store import issue_refresh_token


class Rejected(StrEnum):
    INVALID = "invalid"  # → 401
    REUSED = "reused"  # → family revoked, commit, then 401
    DISABLED = "disabled"  # → 403 account-disabled


@dataclass(frozen=True, slots=True)
class Rotated:
    refresh_token: str  # the new raw token, for the cookie
    family_id: uuid.UUID
    role: str


async def rotate_refresh_token(
    session: AsyncSession, *, token_hash: bytes, user_id: uuid.UUID
) -> Rotated | Rejected:
    # Follow steps 1-5 of the docstring, in order. Each repository call takes (session, …) and is awaited.
    user = await repository.lock_user(session, user_id)
    if user is None:
        return Rejected.INVALID
    if not user.is_active:
        return Rejected.DISABLED

    family_id = await repository.mark_used(session, token_hash)
    if family_id is None:
        token = await repository.read_token(session, token_hash)
        if token is not None and token.used_at is not None:
            await repository.revoke_family(session, token.family_id)
            return Rejected.REUSED
        return Rejected.INVALID

    new_token = await issue_refresh_token(session, user_id, family_id)
    return Rotated(refresh_token=new_token, family_id=family_id, role=user.role)
