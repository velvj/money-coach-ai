"""Seed steps 1 and 2a (PRD F17): one admin and two users with fixed IDs, for the local app and the evals.

Asha and Ravi are two accounts so that "one user never sees the other's data" can be tried by hand. Their
password is typed in when the seed runs: this repository is public, so it must not hold a working login.
Asha is also set up with a copy of the Salaried template, so money features can be used before the
onboarding screen exists; Ravi is left as a new user. The personas come later in M2, the knowledge documents
in M4.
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
from app.modules.seed.templates import SALARIED
from app.modules.templates.service import copy_default
from app.modules.users.repository import start_onboarding


@dataclass(frozen=True, slots=True)
class SeedUser:
    id: uuid.UUID
    email: str
    role: Role
    template_id: uuid.UUID | None = None  # the default this user gets a copy of; None = not onboarded


# example.com is reserved for examples (RFC 2606), so these can never be someone's real address
ADMIN = SeedUser(uuid.UUID("00000000-0000-7000-8000-000000000001"), "admin@example.com", "admin")
ASHA = SeedUser(uuid.UUID("00000000-0000-7000-8000-000000000002"), "asha@example.com", "user", SALARIED.id)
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


async def onboard_seed_user(maker: async_sessionmaker[AsyncSession], user: SeedUser) -> bool:
    """What onboarding does, with fixed IDs: base currency INR and a copy of the template. False if the user
    is already onboarded, by an earlier run or by hand."""
    if user.template_id is None:
        return False
    async with user_transaction(Actor(user.id), sessionmaker=maker) as session:
        if not await start_onboarding(session, user.id, base_currency="INR"):
            return False
        # made from the user's ID and the name, so a category added later doesn't move the other IDs
        await copy_default(session, user.id, user.template_id, new_id=lambda name: uuid.uuid5(user.id, name))
    return True
