"""The models mirror the tables made by migration 0002: same columns, nullability, keys and FK names."""

import pytest
from sqlalchemy import Engine, create_engine, inspect
from sqlalchemy.schema import Table

from app.core.all_models import Base
from app.core.settings import get_settings

TABLES = Base.metadata.sorted_tables


@pytest.fixture(scope="module")
def engine() -> Engine:
    return create_engine(get_settings().migration_database_url)


def test_all_29_tables_are_modelled() -> None:
    assert len(TABLES) == 29


@pytest.mark.parametrize("table", TABLES, ids=[t.fullname for t in TABLES])
def test_model_matches_table(engine: Engine, table: Table) -> None:
    insp = inspect(engine)
    db_cols = {c["name"]: c for c in insp.get_columns(table.name, schema=table.schema)}
    assert set(db_cols) == set(table.columns.keys())
    for col in table.columns:
        db = db_cols[col.name]
        assert db["nullable"] == col.nullable, f"{col.name} nullable"
        if col.identity is None and col.computed is None:
            assert (db["default"] is not None) == (col.server_default is not None), f"{col.name} default"
    db_pk = insp.get_pk_constraint(table.name, schema=table.schema)["constrained_columns"]
    assert set(db_pk) == {c.name for c in table.primary_key.columns}
    db_fks = {fk["name"] for fk in insp.get_foreign_keys(table.name, schema=table.schema)}
    assert db_fks == {fk.name for fk in table.foreign_key_constraints}
