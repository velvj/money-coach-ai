"""Alembic environment. Runs as mc_owner; the version table lives in `ops` (DB_DESIGN 3.1: bootstrap.sql
creates `ops` because Alembic writes ops.alembic_version before migration 0001 runs).
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.settings import get_settings

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None  # models arrive with each feature; migrations are written by hand and reviewed
VERSION_SCHEMA = "ops"


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().migration_database_url.render_as_string(hide_password=True),
        target_metadata=target_metadata,
        literal_binds=True,
        version_table_schema=VERSION_SCHEMA,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(get_settings().migration_database_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata, version_table_schema=VERSION_SCHEMA
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
