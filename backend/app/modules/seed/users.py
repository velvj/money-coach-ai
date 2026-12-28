"""Seed step 1 (PRD F17): one admin and two users with fixed IDs, for the local app and the evals.

Asha and Ravi are two accounts so that "one user never sees the other's data" can be tried by hand. Their
password is typed in when the seed runs: this repository is public, so it must not hold a working login.
Steps 2 (templates, personas) and 3 (knowledge documents) come with M2 and M4.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import Actor, set_actor, user_transaction
from app.core.security import hash_password
from app.core.tokens import Role
from app.modules.auth import repository
from app.modules.auth.passwords import check_new_password
from app.modules.auth.service import email_taken_or


@dataclass(frozen=True, slots=True)
class SeedUser:
    id: uuid.UUID
    email: str
    role: Role


# example.com is reserved for examples (RFC 2606), so these can never be someone's real address
ADMIN = SeedUser(uuid.UUID("00000000-0000-7000-8000-000000000001"), "admin@example.com", "admin")
ASHA = SeedUser(uuid.UUID("00000000-0000-7000-8000-000000000002"), "asha@example.com", "user")
RAVI = SeedUser(uuid.UUID("00000000-0000-7000-8000-000000000003"), "ravi@example.com", "user")
SEED_USERS = (ADMIN, ASHA, RAVI)


async def missing_users(maker: async_sessionmaker[AsyncSession], users: Sequence[SeedUser]) -> list[SeedUser]:
    async with user_transaction(Actor(users[0].id, "admin"), sessionmaker=maker) as session:
        found = await session.scalars(
            text("SELECT id FROM auth.users WHERE id = ANY(:ids)"), {"ids": [user.id for user in users]}
        )
        existing = set(found)
    return [user for user in users if user.id not in existing]


async def seed_users(maker: async_sessionmaker[AsyncSession], users: list[SeedUser], password: str) -> None:
    """All or none. Each row is written as its own user with the admin role (DB_DESIGN 6.1 "Admin seeds"),
    so row-level security checks it like any other write."""
    check_new_password(password)  # PRD BR-A1
    hashes = [await hash_password(password) for _ in users]  # slow, so before the transaction opens
    try:
        async with maker() as session, session.begin():
            for user, password_hash in zip(users, hashes, strict=True):
                await set_actor(session, Actor(user.id, "admin"))
                await repository.insert_user(session, user.id, user.email, password_hash, role=user.role)
    except IntegrityError as exc:
        raise email_taken_or(exc) from None
