"""Row-level security (DB_DESIGN 5, 13): isolation on all 18 tables, fail closed, and the catalog check."""

import psycopg
import pytest

from tests.db.conftest import SeededUser, as_user, connect

# (table, owner column) for the 18 user-owned tables with ENABLE + FORCE (DB_DESIGN 5.2)
RLS_TABLES = [
    ("auth.users", "id"),
    ("auth.refresh_tokens", "user_id"),
    ("money.data_versions", "user_id"),
    ("money.templates", "user_id"),
    ("money.categories", "user_id"),
    ("money.import_jobs", "user_id"),
    ("money.export_jobs", "user_id"),
    ("money.transactions", "user_id"),
    ("money.deleted_fingerprints", "user_id"),
    ("money.user_rules", "user_id"),
    ("money.merchant_category_cache", "user_id"),
    ("money.budgets", "user_id"),
    ("money.alerts", "user_id"),
    ("money.notifications", "user_id"),
    ("ai.chat_threads", "user_id"),
    ("ai.chat_messages", "user_id"),
    ("ai.user_memories", "user_id"),
    ("ai.merchant_embeddings", "user_id"),
]
TABLE_IDS = [t for t, _ in RLS_TABLES]

# Global or system tables, protected by grants instead (DB_DESIGN 5.2 "Not under RLS")
GLOBAL_TABLES = {
    "money.fx_rates",
    "ai.knowledge_docs",
    "ai.doc_chunks",
    "ai.eval_runs",
    "ai.llm_usage",
    "ai.guardrail_events",
    "auth.deleted_users",
}

# The RLS tables mc_mcp may read (DB_DESIGN 6.1); its auth.users grant is column-limited
MCP_READABLE = {
    "auth.users",
    "money.data_versions",
    "money.categories",
    "money.transactions",
    "money.budgets",
    "ai.merchant_embeddings",
}


def _owners(conn: psycopg.Connection, table: str, column: str) -> list[object]:
    """Every row the role can see, with no WHERE: RLS alone must do the filtering."""
    return [row[0] for row in conn.execute(f"SELECT {column} FROM {table}").fetchall()]  # noqa: S608 (fixed list)


@pytest.mark.parametrize("role", ["mc_app", "mc_readonly"])
@pytest.mark.parametrize(("table", "column"), RLS_TABLES, ids=TABLE_IDS)
def test_user_a_sees_only_own_rows(
    users: tuple[SeededUser, SeededUser], role: str, table: str, column: str
) -> None:
    a, b = users
    with as_user(role, a.id) as conn:
        owners = _owners(conn, table, column)
    assert a.id in owners, "A must see their own row"
    assert b.id not in owners, "A must never see B's row"
    assert set(owners) <= {a.id, None}  # templates: NULL = admin defaults, readable by everyone


@pytest.mark.parametrize(("table", "column"), [rc for rc in RLS_TABLES if rc[0] in MCP_READABLE])
def test_mcp_sees_only_own_rows(users: tuple[SeededUser, SeededUser], table: str, column: str) -> None:
    a, b = users
    with as_user("mc_mcp", a.id) as conn:
        owners = _owners(conn, table, column)
    assert a.id in owners
    assert b.id not in owners


@pytest.mark.parametrize(("table", "column"), RLS_TABLES, ids=TABLE_IDS)
def test_no_user_set_sees_nothing(users: tuple[SeededUser, SeededUser], table: str, column: str) -> None:
    """Fail closed: a transaction that never set app.user_id gets nobody's rows."""
    with as_user("mc_app", None) as conn:
        assert set(_owners(conn, table, column)) <= {None}  # templates: the admin defaults, as above


def test_set_config_outside_a_transaction_does_not_stick(users: tuple[SeededUser, SeededUser]) -> None:
    """The autocommit trap (fix 18): a local set_config ends with its own statement."""
    a, _ = users
    with connect("mc_app") as conn:
        conn.execute("SELECT set_config('app.user_id', %s, true)", (str(a.id),))
        assert conn.execute("SELECT count(*) FROM money.transactions").fetchone() == (0,)


def test_user_cannot_write_a_row_for_someone_else(users: tuple[SeededUser, SeededUser]) -> None:
    """WITH CHECK: A cannot insert a row owned by B."""
    a, b = users
    with as_user("mc_app", a.id) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("INSERT INTO ai.user_memories (user_id, content) VALUES (%s, 'sneaky')", (b.id,))


def test_catalog_every_user_table_has_forced_rls_and_a_policy() -> None:
    """CI catalog check (fix 12): any new table in auth/money/ai must be in one list or the other."""
    with connect("mc_owner") as conn:
        rows = conn.execute(
            """
            SELECT n.nspname || '.' || c.relname, c.relrowsecurity, c.relforcerowsecurity,
                   (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid)
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relkind IN ('r', 'p') AND n.nspname IN ('auth', 'money', 'ai')
            """
        ).fetchall()
    found = {name: (enabled, forced, policies) for name, enabled, forced, policies in rows}
    assert set(found) == set(TABLE_IDS) | GLOBAL_TABLES, "a table is in neither list"
    for name in TABLE_IDS:
        assert found[name] == (True, True, found[name][2]) and found[name][2] >= 1, name
    for name in GLOBAL_TABLES:
        assert found[name][0] is False, f"{name} is global and should not have RLS"
