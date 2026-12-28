"""Role limits, the users_guard trigger and the SECURITY DEFINER functions (DB_DESIGN 4.1, 5.3-5.4, 6)."""

import uuid

import psycopg
import pytest

from tests.db.conftest import SeededUser, as_user, connect


def test_mcp_cannot_read_password_hash(users: tuple[SeededUser, SeededUser]) -> None:
    a, _ = users
    with as_user("mc_mcp", a.id) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("SELECT password_hash FROM auth.users")


def test_mcp_cannot_delete_transactions(users: tuple[SeededUser, SeededUser]) -> None:
    a, _ = users
    with as_user("mc_mcp", a.id) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("DELETE FROM money.transactions")


def test_app_cannot_create_tables(users: tuple[SeededUser, SeededUser]) -> None:
    a, _ = users
    with as_user("mc_app", a.id) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("CREATE TABLE money.sneaky (id int)")


def test_app_cannot_read_the_migration_table(users: tuple[SeededUser, SeededUser]) -> None:
    a, _ = users
    with as_user("mc_app", a.id) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("SELECT * FROM ops.alembic_version")


def test_app_cannot_change_the_audit_log(users: tuple[SeededUser, SeededUser]) -> None:
    """Append-only (BR-AD2)."""
    a, _ = users
    with as_user("mc_app", a.id) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("DELETE FROM ops.audit_log")


@pytest.mark.parametrize(("column", "value"), [("role", "admin"), ("is_active", False)])
def test_user_cannot_change_own_role_or_active_flag(
    users: tuple[SeededUser, SeededUser], column: str, value: object
) -> None:
    """users_guard raises 42501 unless the session is an admin (fix 11)."""
    a, _ = users
    with (
        as_user("mc_app", a.id) as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="admin only"),
    ):
        conn.execute(f"UPDATE auth.users SET {column} = %s WHERE id = %s", (value, a.id))  # noqa: S608


def test_admin_can_disable_a_user(users: tuple[SeededUser, SeededUser]) -> None:
    a, b = users
    with as_user("mc_app", a.id, app_role="admin") as conn:
        cur = conn.execute("UPDATE auth.users SET is_active = false WHERE id = %s", (b.id,))
        assert cur.rowcount == 1  # rolled back by as_user


def test_signup_cannot_make_an_admin() -> None:
    """users_signup: a non-admin session can only insert role 'user' (fix 11)."""
    new_id = uuid.uuid7()
    with as_user("mc_app", new_id) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(
            "INSERT INTO auth.users (id, email, password_hash, role) VALUES (%s, %s, 'x', 'admin')",
            (new_id, f"{new_id}@test.local"),
        )


def test_login_lookup_works_before_the_user_is_known(users: tuple[SeededUser, SeededUser]) -> None:
    """auth_api.login_lookup runs as mc_definer, so it finds the row with no app.user_id set (5.3)."""
    a, _ = users
    with as_user("mc_app", None) as conn:
        row = conn.execute(
            "SELECT id, role, is_active FROM auth_api.login_lookup(%s)", (a.email.upper(),)
        ).fetchone()
    assert row == (a.id, "user", True)


def test_definer_functions_are_owned_by_mc_definer() -> None:
    with connect("mc_owner") as conn:
        owners = dict(
            conn.execute(
                """
                SELECT p.proname, r.rolname FROM pg_proc p
                JOIN pg_roles r ON r.oid = p.proowner JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname IN ('auth_api', 'admin_api')
                """
            ).fetchall()
        )
    assert owners == {
        "login_lookup": "mc_definer",
        "refresh_lookup": "mc_definer",
        "user_overview": "mc_definer",
    }


def test_user_overview_needs_admin_and_shows_counts_only(users: tuple[SeededUser, SeededUser]) -> None:
    """BR-AD1: admins see counts, never money rows; a normal session sees nothing."""
    a, b = users
    with as_user("mc_app", a.id) as conn:
        assert conn.execute("SELECT count(*) FROM admin_api.user_overview()").fetchone() == (0,)
    with as_user("mc_app", a.id, app_role="admin") as conn:
        counts = dict(
            conn.execute("SELECT user_id, transaction_count FROM admin_api.user_overview()").fetchall()
        )
        assert counts[a.id] == 1 and counts[b.id] == 1
        # the admin exception is only in the function: the money tables still show A's rows only
        assert conn.execute(
            "SELECT count(*) FROM money.transactions WHERE user_id = %s", (b.id,)
        ).fetchone() == (0,)


def test_jobs_role_works_across_users_but_not_on_passwords(users: tuple[SeededUser, SeededUser]) -> None:
    """mc_jobs is BYPASSRLS for the schedulers, with column-limited grants (6.2)."""
    a, b = users
    with as_user("mc_jobs", None) as conn:
        owners = {r[0] for r in conn.execute("SELECT user_id FROM money.transactions").fetchall()}
        assert {a.id, b.id} <= owners
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT password_hash FROM auth.users")


@pytest.mark.parametrize(("role", "expected"), [("mc_app", "10s"), ("mc_mcp", "5s"), ("mc_jobs", "1min")])
def test_role_statement_timeouts(role: str, expected: str) -> None:
    """DB_DESIGN 6.3, set in bootstrap.sql."""
    with connect(role) as conn:
        assert conn.execute("SHOW statement_timeout").fetchone() == (expected,)
