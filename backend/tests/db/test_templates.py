"""Default templates and their copies in the database (PRD F4, BR-T1, BR-T7; F17 step 2a)."""

import uuid
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import cli
from app.core.db import Actor
from app.modules.seed.templates import SALARIED, SEED_TEMPLATES
from app.modules.seed.users import ASHA, SEED_USERS, SeedUser
from app.modules.templates import repository
from app.modules.templates.schemas import DefaultTemplate
from app.modules.templates.service import DefaultTemplateNotFound, copy_default
from app.modules.users.repository import start_onboarding
from tests.db.conftest import PASSWORD, SeededUser, connect, rolled_back, type_in

Maker = async_sessionmaker[AsyncSession]
Users = tuple[SeededUser, SeededUser]


def rows(sql: str, *params: Any) -> list[tuple[Any, ...]]:
    with connect("mc_owner") as conn:
        return conn.execute(sql, params).fetchall()


def test_seed_adds_the_defaults_and_sets_up_one_user(
    seeds: tuple[SeedUser, ...],
    templates: tuple[DefaultTemplate, ...],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    type_in(monkeypatch, PASSWORD)
    assert cli.main(["seed"]) == 0

    defaults = rows(
        "SELECT kind, name, user_id, jsonb_array_length(default_categories), fields->0->>'label'"
        " FROM money.templates WHERE id = ANY(%s) ORDER BY id",
        [t.id for t in templates],
    )
    assert defaults == [
        ("salaried", "Salaried professional", None, 16, "Payment method"),
        ("student", "Student", None, 11, "Payment method"),
        ("freelancer", "Freelancer", None, 11, "Payment method"),
    ]

    admin, asha, ravi = seeds
    accounts = "SELECT base_currency, onboarded_at IS NOT NULL FROM auth.users WHERE id = %s"
    assert rows(accounts, asha.id) == [("INR", True)]
    assert rows(accounts, admin.id) == rows(accounts, ravi.id) == [(None, False)]
    assert rows(
        "SELECT id, kind, name, default_categories FROM money.templates WHERE user_id = %s", asha.id
    ) == [(uuid.uuid5(asha.id, "template"), "salaried", "Salaried professional", None)]
    categories = rows(
        "SELECT id, name, grp, system_kind, sort_order FROM money.categories WHERE user_id = %s"
        " ORDER BY array_position(ARRAY['system','income','expenses','savings'], grp), sort_order",
        asha.id,
    )
    assert [row[1:] for row in categories[:6]] == [
        ("Uncategorised", "system", "uncategorised", 0),
        ("Transfer", "system", "transfer", 1),
        ("Salary", "income", None, 0),
        ("Other income", "income", None, 1),
        ("Rent", "expenses", None, 0),
        ("EMI", "expenses", None, 1),
    ]
    assert len(categories) == 18
    assert categories[2][0] == uuid.uuid5(asha.id, "category:salary")


def test_a_second_seed_keeps_what_people_changed(
    seeds: tuple[SeedUser, ...],
    templates: tuple[DefaultTemplate, ...],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    type_in(monkeypatch, PASSWORD)
    assert cli.main(["seed"]) == 0
    asha = seeds[1]
    with connect("mc_owner") as conn:
        conn.execute("UPDATE money.templates SET name = 'Edited' WHERE id = %s", (templates[0].id,))
        conn.execute("DELETE FROM money.categories WHERE user_id = %s AND name = 'Fuel'", (asha.id,))
    capsys.readouterr()
    assert cli.main(["seed"]) == 0
    assert "set up" not in capsys.readouterr().out
    assert rows("SELECT name FROM money.templates WHERE id = %s", templates[0].id) == [("Edited",)]
    assert rows("SELECT count(*) FROM money.categories WHERE user_id = %s", asha.id) == [(17,)]


async def test_a_copy_does_not_follow_the_default(maker: Maker) -> None:
    user_id = uuid.uuid7()
    default = SALARIED.model_copy(update={"id": uuid.uuid7()})
    async with rolled_back(maker, Actor(user_id, "admin")) as s:
        await s.execute(
            text("INSERT INTO auth.users (id, email, password_hash) VALUES (:id, :email, 'x')"),
            {"id": user_id, "email": f"{user_id}@test.local"},
        )
        assert await repository.insert_default(s, default)
        copy_id = await copy_default(s, user_id, default.id)
        await s.execute(
            text("UPDATE money.templates SET name = 'New', fields = '[]' WHERE id = :id"), {"id": default.id}
        )
        copy = (
            await s.execute(
                text("SELECT name, fields->0->>'key' FROM money.templates WHERE id = :id"), {"id": copy_id}
            )
        ).one()
        assert tuple(copy) == ("Salaried professional", str(SALARIED.fields[0].key))


async def test_only_a_default_that_is_not_retired_can_be_copied(users: Users, maker: Maker) -> None:
    a, b = users
    retired = SALARIED.model_copy(update={"id": uuid.uuid7()})
    async with rolled_back(maker, Actor(b.id, "admin")) as s:
        await repository.insert_default(s, retired)
        await s.execute(
            text("UPDATE money.templates SET retired_at = now() WHERE id = :id"), {"id": retired.id}
        )
        own = await s.scalar(text("SELECT id FROM money.templates WHERE user_id = :id"), {"id": b.id})
        for wrong in (retired.id, own, uuid.uuid7()):
            with pytest.raises(DefaultTemplateNotFound):
                await copy_default(s, a.id, wrong)


async def test_a_normal_user_can_not_write_a_default(users: Users, maker: Maker) -> None:
    async with rolled_back(maker, Actor(users[0].id)) as s:
        with pytest.raises(DBAPIError) as caught:
            await repository.insert_default(s, SALARIED.model_copy(update={"id": uuid.uuid7()}))
        assert getattr(caught.value.orig, "sqlstate", None) == "42501"  # row-level security


async def test_onboarding_happens_once(users: Users, maker: Maker) -> None:
    async with rolled_back(maker, Actor(users[0].id)) as s:
        assert await start_onboarding(s, users[0].id, base_currency="INR", display_currency="USD")
        assert not await start_onboarding(s, users[0].id, base_currency="EUR")
        assert not await start_onboarding(s, users[1].id, base_currency="EUR")  # someone else's row
        row = (await s.execute(text("SELECT base_currency, display_currency FROM auth.users"))).all()
        assert [tuple(r) for r in row] == [("INR", "USD")]


def test_only_asha_is_set_up() -> None:
    assert [u.email for u in SEED_USERS if u.template_id] == [ASHA.email]
    assert ASHA.template_id in [t.id for t in SEED_TEMPLATES]
