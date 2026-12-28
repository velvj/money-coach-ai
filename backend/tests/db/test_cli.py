"""The commands of app/cli.py against the test database (PRD BR-A9, F17 step 1).

The accounts here are throwaway ones: the real seeded accounts may exist in this database and stay untouched.
"""

import asyncio
import uuid
from collections.abc import Iterator

import pytest

from app import cli
from app.core.security import verify_password
from app.modules.seed.templates import SEED_TEMPLATES
from app.modules.seed.users import SEED_USERS, SeedUser
from tests.db.conftest import PASSWORD, connect, type_in


@pytest.fixture
def email() -> Iterator[str]:
    """An address for one test; whatever account it gets is deleted afterwards."""
    address = f"cli-{uuid.uuid4()}@test.local"
    yield address
    with connect("mc_owner") as conn:
        conn.execute("DELETE FROM auth.users WHERE lower(email) = lower(%s)", (address,))


def account(email: str) -> tuple[uuid.UUID, str, str, bool, int] | None:
    with connect("mc_owner") as conn:
        return conn.execute(  # type: ignore[return-value]
            "SELECT id, role, password_hash, is_active,"
            " (SELECT count(*) FROM money.data_versions v WHERE v.user_id = u.id)"
            " FROM auth.users u WHERE email = %s",
            (email,),
        ).fetchone()


def test_create_admin(
    email: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    type_in(monkeypatch, PASSWORD + "\r\n")
    assert cli.main(["create-admin", "--email", email]) == 0
    created = account(email)
    assert created is not None
    user_id, role, password_hash, is_active, versions = created
    assert (role, is_active, versions) == ("admin", True, 1)
    assert asyncio.run(verify_password(PASSWORD, password_hash))
    output = capsys.readouterr()
    assert str(user_id) in output.out
    assert PASSWORD not in output.out + output.err


@pytest.mark.parametrize(
    ("password", "message"),
    [
        ("Too-Sh0rt", "password: String should have at least 10 characters"),
        ("Password123", "This password is too common"),
        ("", "password: String should have at least 10 characters"),
    ],
)
def test_create_admin_follows_the_password_rules(
    email: str,
    password: str,
    message: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    type_in(monkeypatch, password)
    assert cli.main(["create-admin", "--email", email]) == 1
    error = capsys.readouterr().err
    assert message in error
    assert not password or password not in error
    assert account(email) is None


def test_an_existing_user_is_never_turned_into_an_admin(
    email: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with connect("mc_owner") as conn:
        conn.execute("INSERT INTO auth.users (email, password_hash) VALUES (%s, 'old')", (email,))
    type_in(monkeypatch, PASSWORD)
    assert cli.main(["create-admin", "--email", email.upper()]) == 1
    assert "An account with this email already exists." in capsys.readouterr().err
    assert account(email)[1:3] == ("user", "old")  # type: ignore[index]


def test_at_a_terminal_the_password_is_asked_twice(
    email: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answers = iter([PASSWORD, PASSWORD + "x"])
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(answers))
    assert cli.main(["create-admin", "--email", email]) == 1
    assert "The two passwords are different." in capsys.readouterr().err
    assert account(email) is None


def test_seed_can_run_again_and_changes_nothing(
    seeds: tuple[SeedUser, ...], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    type_in(monkeypatch, PASSWORD)
    assert cli.main(["seed"]) == 0
    first = [account(user.email) for user in seeds]
    assert [(row[0], row[1], row[4]) for row in first if row] == [(user.id, user.role, 1) for user in seeds]

    type_in(monkeypatch, "another-password-9")
    assert cli.main(["seed"]) == 0
    assert [account(user.email) for user in seeds] == first
    assert capsys.readouterr().out.count("already there") == len(seeds) + len(SEED_TEMPLATES)


def test_seed_refuses_a_common_password(
    seeds: tuple[SeedUser, ...], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    type_in(monkeypatch, "password123")
    assert cli.main(["seed"]) == 1
    assert "This password is too common" in capsys.readouterr().err
    assert [account(user.email) for user in seeds] == [None] * len(seeds)


def test_seed_writes_all_accounts_or_none(
    seeds: tuple[SeedUser, ...], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    last = seeds[-1]
    with connect("mc_owner") as conn:  # someone already signed up with the last address
        conn.execute("INSERT INTO auth.users (email, password_hash) VALUES (%s, 'x')", (last.email,))
    type_in(monkeypatch, PASSWORD)
    assert cli.main(["seed"]) == 1
    assert "An account with this email already exists." in capsys.readouterr().err
    assert [account(user.email) for user in seeds[:-1]] == [None] * (len(seeds) - 1)


def test_the_seeded_ids_are_fixed() -> None:
    """Later seed steps and the evals point at these IDs."""
    assert [(str(user.id)[-1], user.email, user.role) for user in SEED_USERS] == [
        ("1", "admin@example.com", "admin"),
        ("2", "asha@example.com", "user"),
        ("3", "ravi@example.com", "user"),
    ]
