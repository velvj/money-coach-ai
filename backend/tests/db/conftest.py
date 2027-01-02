"""Database test fixtures (DB_DESIGN 13).

Needs Postgres at `upgrade head`: Docker locally, a service container in CI.

Rows are written as mc_owner (BYPASSRLS) and committed, because each role under test reads them over its own
connection. Each run uses fresh uuid7 IDs, and the users are deleted at the end (everything else cascades).
"""

import io
import os
import secrets
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

import psycopg
import pytest
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app import cli
from app.core.db import Actor, set_actor
from app.core.settings import _REPO_ROOT_ENV, get_settings
from app.modules.seed.templates import SEED_TEMPLATES
from app.modules.seed.users import SEED_USERS, SeedUser
from app.modules.templates.schemas import DefaultTemplate

PASSWORD = "plum-kettle-orbit-41"  # noqa: S105 - test data


class _RolePasswords(BaseSettings):
    model_config = SettingsConfigDict(env_file=_REPO_ROOT_ENV, env_file_encoding="utf-8", extra="ignore")

    mc_owner_pw: SecretStr
    mc_app_pw: SecretStr
    mc_mcp_pw: SecretStr
    mc_jobs_pw: SecretStr
    mc_readonly_pw: SecretStr


def connect(role: str) -> psycopg.Connection:
    """An autocommit connection as one of the six roles; tests open their own transactions."""
    s = get_settings()
    pw: SecretStr = getattr(_RolePasswords(), f"{role}_pw")  # type: ignore[call-arg]
    return psycopg.connect(
        host=s.db_host,
        port=s.db_port,
        dbname=s.db_name,
        user=role,
        password=pw.get_secret_value(),
        autocommit=True,
        connect_timeout=int(os.environ.get("PGCONNECT_TIMEOUT", "5")),
    )


@contextmanager
def as_user(role: str, user_id: uuid.UUID | None, app_role: str = "user") -> Iterator[psycopg.Connection]:
    """One transaction that first sets the user, like every request (DB_DESIGN 5.1); always rolled back."""
    with connect(role) as conn, conn.transaction(force_rollback=True):
        if user_id is not None:
            conn.execute(
                "SELECT set_config('app.user_id', %s, true), set_config('app.role', %s, true)",
                (str(user_id), app_role),
            )
        yield conn


@dataclass(frozen=True)
class SeededUser:
    id: uuid.UUID
    email: str
    category_id: uuid.UUID
    thread_id: uuid.UUID


def _vector(value: float) -> str:
    return "[" + ",".join([str(value)] * 768) + "]"


def _seed_user(conn: psycopg.Connection, label: str) -> SeededUser:
    """One row for this user in each of the 18 RLS tables (DB_DESIGN 5.2)."""
    u, t, c, ij, al, th = (uuid.uuid7() for _ in range(6))
    email = f"{label}-{u}@test.local"
    p: dict[str, object] = {"u": u, "t": t, "c": c, "ij": ij, "al": al, "th": th, "email": email}
    for key in ("tok", "sha", "fp", "dfp"):  # 32-byte hashes, as the CHECKs require
        p[key] = secrets.token_bytes(32)
    statements = [
        "INSERT INTO auth.users (id, email, password_hash) VALUES (%(u)s, %(email)s, 'not-a-real-hash')",
        "INSERT INTO auth.refresh_tokens (user_id, family_id, token_hash, expires_at)"
        " VALUES (%(u)s, uuidv7(), %(tok)s, now() + interval '1 day')",
        "INSERT INTO money.data_versions (user_id) VALUES (%(u)s)",
        "INSERT INTO money.templates (id, user_id, kind, name) VALUES (%(t)s, %(u)s, 'custom', 'Mine')",
        "INSERT INTO money.categories (id, user_id, template_id, name, grp)"
        " VALUES (%(c)s, %(u)s, %(t)s, 'Food', 'expenses')",
        "INSERT INTO money.import_jobs (id, user_id, file_name, file_sha256, storage_key)"
        " VALUES (%(ij)s, %(u)s, 'a.csv', %(sha)s, 'users/x/imports/a.csv')",
        "INSERT INTO money.export_jobs (user_id) VALUES (%(u)s)",
        "INSERT INTO money.transactions (user_id, category_id, type, txn_date, original_amount,"
        " original_currency, fx_rate, fx_rate_date, base_amount, source, import_job_id, fingerprint)"
        " VALUES (%(u)s, %(c)s, 'expense', current_date, 10, 'INR', 1, current_date, 10, 'import',"
        " %(ij)s, %(fp)s)",
        "INSERT INTO money.deleted_fingerprints (user_id, fingerprint) VALUES (%(u)s, %(dfp)s)",
        "INSERT INTO money.user_rules (user_id, merchant_key, category_id) VALUES (%(u)s, 'shop', %(c)s)",
        "INSERT INTO money.merchant_category_cache (user_id, merchant_key, category_id)"
        " VALUES (%(u)s, 'shop', %(c)s)",
        "INSERT INTO money.budgets (user_id, category_id, amount, effective_from)"
        " VALUES (%(u)s, %(c)s, 100, date_trunc('month', current_date)::date)",
        "INSERT INTO money.alerts (id, user_id, category_id, category_name_snapshot, month, threshold,"
        " spend_at_fire, budget_at_fire)"
        " VALUES (%(al)s, %(u)s, %(c)s, 'Food', date_trunc('month', current_date)::date, 80, 80, 100)",
        "INSERT INTO money.notifications (user_id, kind, alert_id) VALUES (%(u)s, 'budget_warning', %(al)s)",
        "INSERT INTO ai.chat_threads (id, user_id) VALUES (%(th)s, %(u)s)",
        "INSERT INTO ai.chat_messages (user_id, thread_id, role, content)"
        " VALUES (%(u)s, %(th)s, 'user', 'hi')",
        "INSERT INTO ai.user_memories (user_id, content) VALUES (%(u)s, 'Prefers short answers')",
        "INSERT INTO ai.merchant_embeddings (user_id, merchant_key, embedding, model)"
        " VALUES (%(u)s, 'shop', %(vec)s::ext.vector, 'test-embed')",
    ]
    p["vec"] = _vector(0.1)
    for sql in statements:
        conn.execute(sql, p)
    return SeededUser(id=u, email=email, category_id=c, thread_id=th)


@pytest.fixture(scope="session")
def users() -> Iterator[tuple[SeededUser, SeededUser]]:
    """Users A and B, each with one row in every RLS table."""
    with connect("mc_owner") as conn:
        with conn.transaction():
            a = _seed_user(conn, "a")
            b = _seed_user(conn, "b")
        yield a, b
        conn.execute("DELETE FROM auth.users WHERE id = ANY(%s)", ([a.id, b.id],))


# --- async fixtures for the app's own code (Brick 1.2) ----------------------------------------------


@pytest.fixture
async def maker() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """The app's sessionmaker shape, as mc_app. NullPool: each test has its own event loop, and a pooled
    async connection must not outlive the loop that opened it."""
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool, hide_parameters=True)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@asynccontextmanager
async def rolled_back(maker: async_sessionmaker[AsyncSession], actor: Actor) -> AsyncIterator[AsyncSession]:
    """Like `user_transaction`, but always rolled back, so tests leave no rows behind."""
    async with maker() as session:
        tx = await session.begin()
        try:
            await set_actor(session, actor)
            yield session
        finally:
            await tx.rollback()


# --- the seed command under throwaway IDs (Bricks 1.7, 2.1) ------------------------------------------


def type_in(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(text))


@pytest.fixture
def templates(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[DefaultTemplate, ...]]:
    """The 3 defaults under throwaway IDs."""
    copies = tuple(t.model_copy(update={"id": uuid.uuid7()}) for t in SEED_TEMPLATES)
    monkeypatch.setattr(cli, "SEED_TEMPLATES", copies)
    yield copies
    with connect("mc_owner") as conn:
        conn.execute("DELETE FROM money.templates WHERE id = ANY(%s)", ([t.id for t in copies],))


@pytest.fixture
def seeds(
    monkeypatch: pytest.MonkeyPatch, templates: tuple[DefaultTemplate, ...]
) -> Iterator[tuple[SeedUser, ...]]:
    test_id = {real.id: copy.id for real, copy in zip(SEED_TEMPLATES, templates, strict=True)}
    users = tuple(
        SeedUser(
            uuid.uuid7(),
            f"seed-{uuid.uuid4()}@test.local",
            user.role,
            test_id[user.template_id] if user.template_id else None,
        )
        for user in SEED_USERS
    )
    monkeypatch.setattr(cli, "SEED_USERS", users)
    yield users
    with connect("mc_owner") as conn:
        conn.execute("DELETE FROM auth.users WHERE email = ANY(%s)", ([user.email for user in users],))


# --- a user with a money sheet, for the money endpoints (Brick 2.2) ----------------------------------


@dataclass(frozen=True)
class Book:
    """An onboarded user and the IDs of their categories, by name."""

    user_id: uuid.UUID
    categories: dict[str, uuid.UUID]


_BOOK_CATEGORIES = (
    ("Salary", "income", None),
    ("Food", "expenses", None),
    ("Shopping", "expenses", None),
    ("SIP", "savings", None),
    ("Uncategorised", "system", "uncategorised"),
    ("Transfer", "system", "transfer"),
)


@contextmanager
def new_book(*, currency: str = "INR", timezone: str = "Asia/Kolkata") -> Iterator[Book]:
    """Also has "Old", an archived category, and "Clothes", which was merged into Shopping."""
    uid, template = uuid.uuid7(), uuid.uuid7()
    ids = {name: uuid.uuid7() for name in (*(c[0] for c in _BOOK_CATEGORIES), "Old", "Clothes")}
    add_category = (
        "INSERT INTO money.categories (id, user_id, template_id, name, grp, system_kind, archived_at,"
        " merged_into_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
    )
    with connect("mc_owner") as conn:
        with conn.transaction():
            conn.execute(
                "INSERT INTO auth.users (id, email, password_hash, base_currency, timezone, onboarded_at)"
                " VALUES (%s, %s, 'x', %s, %s, now())",
                (uid, f"book-{uid}@test.local", currency, timezone),
            )
            conn.execute("INSERT INTO money.data_versions (user_id) VALUES (%s)", (uid,))
            conn.execute(
                "INSERT INTO money.templates (id, user_id, kind, name) VALUES (%s, %s, 'custom', 'Mine')",
                (template, uid),
            )
            for name, grp, system_kind in _BOOK_CATEGORIES:
                conn.execute(add_category, (ids[name], uid, template, name, grp, system_kind, None, None))
            long_ago = datetime(2026, 1, 1, tzinfo=UTC)
            conn.execute(add_category, (ids["Old"], uid, template, "Old", "expenses", None, long_ago, None))
            merged = (ids["Clothes"], uid, template, "Clothes", "expenses", None, long_ago, ids["Shopping"])
            conn.execute(add_category, merged)
        try:
            yield Book(uid, ids)
        finally:
            conn.execute("DELETE FROM ops.outbox WHERE msg_key = %s", (str(uid),))
            conn.execute("DELETE FROM auth.users WHERE id = %s", (uid,))
