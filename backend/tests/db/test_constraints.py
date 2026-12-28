"""Composite FKs, CHECKs and the FK-index check (DB_DESIGN 4, 13; ADR-0012 D1, D4)."""

import psycopg
import pytest

from tests.db.conftest import SeededUser, as_user, connect

INSERT_TXN = (
    "INSERT INTO money.transactions (user_id, category_id, type, txn_date, original_amount,"
    " original_currency, fx_rate, fx_rate_date, base_amount, status, source, fingerprint)"
    " VALUES (%(u)s, %(c)s, %(type)s, current_date, %(amount)s, 'INR', %(rate)s, %(rate_date)s, %(base)s,"
    " %(status)s, 'manual', sha256('x'::bytea))"
)


def _txn(user: SeededUser, **overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "u": user.id,
        "c": user.category_id,
        "type": "expense",
        "amount": 10,
        "rate": 1,
        "rate_date": "2026-12-01",
        "base": 10,
        "status": "posted",
    }
    values.update(overrides)
    return values


def test_valid_transaction_is_accepted(users: tuple[SeededUser, SeededUser]) -> None:
    a, _ = users
    with as_user("mc_app", a.id) as conn:
        conn.execute(INSERT_TXN, _txn(a))


def test_category_of_another_user_is_refused(users: tuple[SeededUser, SeededUser]) -> None:
    """Composite FK (user_id, category_id): RLS does not filter FK checks, the key itself refuses it (D1)."""
    a, b = users
    with as_user("mc_app", a.id) as conn, pytest.raises(psycopg.errors.ForeignKeyViolation):
        conn.execute(INSERT_TXN, _txn(a, c=b.category_id))


def test_message_in_another_users_thread_is_refused(users: tuple[SeededUser, SeededUser]) -> None:
    a, b = users
    with as_user("mc_app", a.id) as conn, pytest.raises(psycopg.errors.ForeignKeyViolation):
        conn.execute(
            "INSERT INTO ai.chat_messages (user_id, thread_id, role, content) VALUES (%s, %s, 'user', 'hi')",
            (a.id, b.thread_id),
        )


@pytest.mark.parametrize(
    "overrides",
    [
        {"type": "gift"},  # not in the list
        {"amount": 0},  # amounts are positive; the type gives the sign
        {"amount": -5},
        {"base": None},  # posted needs base_amount, fx_rate and fx_rate_date
        {"status": "rate_pending"},  # rate_pending must have them all NULL
    ],
    ids=["bad-type", "zero-amount", "negative-amount", "posted-without-base", "pending-with-rate"],
)
def test_transaction_checks(users: tuple[SeededUser, SeededUser], overrides: dict[str, object]) -> None:
    a, _ = users
    with as_user("mc_app", a.id) as conn, pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(INSERT_TXN, _txn(a, **overrides))


def test_budget_must_start_on_the_first(users: tuple[SeededUser, SeededUser]) -> None:
    a, _ = users
    with as_user("mc_app", a.id) as conn, pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "INSERT INTO money.budgets (user_id, category_id, amount, effective_from)"
            " VALUES (%s, %s, 100, '2026-12-15')",
            (a.id, a.category_id),
        )


def test_alert_threshold_is_80_or_100(users: tuple[SeededUser, SeededUser]) -> None:
    a, _ = users
    with as_user("mc_app", a.id) as conn, pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "INSERT INTO money.alerts (user_id, category_id, category_name_snapshot, month, threshold,"
            " spend_at_fire, budget_at_fire) VALUES (%s, %s, 'Food', '2026-11-01', 90, 90, 100)",
            (a.id, a.category_id),
        )


def test_every_foreign_key_has_a_leading_index() -> None:
    """A delete on the parent must not scan the child (design-postgres-tables; DB_DESIGN 13)."""
    with connect("mc_owner") as conn:
        missing = conn.execute(
            """
            SELECT c.conrelid::regclass::text, c.conname
            FROM pg_constraint c
            JOIN pg_namespace n ON n.oid = c.connamespace
            WHERE c.contype = 'f' AND n.nspname IN ('auth', 'money', 'ai', 'ops')
              AND NOT EXISTS (
                SELECT 1 FROM pg_index i
                WHERE i.indrelid = c.conrelid
                  AND (i.indkey::int2[])[0:cardinality(c.conkey) - 1] @> c.conkey
                  AND (i.indkey::int2[])[0:cardinality(c.conkey) - 1] <@ c.conkey
              )
            ORDER BY 1, 2
            """
        ).fetchall()
    assert missing == []
