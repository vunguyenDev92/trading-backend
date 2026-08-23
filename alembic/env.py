from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from config.settings import get_settings
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from trading_backend.db.models import Base
from trading_backend.db.session import create_database_engine

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    # AppSettings is the source of truth so `alembic upgrade head` and the
    # running API cannot point at different databases. An explicit
    # `sqlalchemy.url` still wins, which is what lets tooling target a
    # throwaway database without rewriting the environment.
    configured = config.get_main_option("sqlalchemy.url")
    if configured:
        return configured
    return get_settings().database.dsn


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def _run_async_migrations() -> None:
    engine: AsyncEngine = create_database_engine(get_settings().database)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(_run_migrations)
    finally:
        await engine.dispose()


def run_migrations_online() -> None:
    asyncio.run(_run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
