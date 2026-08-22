"""Fixtures for tests that need a real PostgreSQL database.

Run them with:

    docker compose --profile test run --rm tests

Without ``TEST_DATABASE_DSN`` every test in this package is skipped, so the
unit suite stays runnable on its own.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from apps.api.main import create_app
from config.settings import (
    AppSettings,
    AuthSettings,
    DatabaseSettings,
    ProviderSettings,
)
from fastapi.testclient import TestClient
from sqlalchemy import text

from trading_backend.db.models import Base
from trading_backend.db.session import create_database_engine

INGESTION_TOKEN = "integration-test-token"  # noqa: S105


@pytest.fixture(scope="session")
def database_dsn() -> str:
    dsn = os.environ.get("TEST_DATABASE_DSN", "").strip()
    if not dsn:
        pytest.skip(
            "TEST_DATABASE_DSN is not set; run "
            "`docker compose --profile test run --rm tests`"
        )
    return dsn


@pytest.fixture(scope="session")
def settings(database_dsn: str) -> AppSettings:
    return AppSettings(
        app_env="test",
        providers=ProviderSettings(storage="memory", ingestion="postgres"),
        database=DatabaseSettings(dsn=database_dsn),
        auth=AuthSettings(ingestion_tokens=INGESTION_TOKEN),
    )


@pytest.fixture(scope="session", autouse=True)
def database_schema(settings: AppSettings) -> None:
    async def reset() -> None:
        engine = create_database_engine(settings.database)
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.drop_all)
                await connection.run_sync(Base.metadata.create_all)
        finally:
            await engine.dispose()

    asyncio.run(reset())


@pytest.fixture(autouse=True)
def clean_database(settings: AppSettings, database_schema: None) -> None:
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)

    async def truncate() -> None:
        engine = create_database_engine(settings.database)
        try:
            async with engine.begin() as connection:
                await connection.execute(text(f"TRUNCATE {tables} CASCADE"))  # noqa: S608
        finally:
            await engine.dispose()

    asyncio.run(truncate())


@pytest.fixture
def client(settings: AppSettings) -> Iterator[TestClient]:
    # The context manager runs the lifespan, so the engine is disposed of.
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def query(settings: AppSettings) -> Callable[[str], list[Any]]:
    """Run read-only SQL against the test database and return every row."""

    def run_query(sql: str) -> list[Any]:
        async def execute() -> list[Any]:
            engine = create_database_engine(settings.database)
            try:
                async with engine.connect() as connection:
                    result = await connection.execute(text(sql))
                    return list(result.all())
            finally:
                await engine.dispose()

        return asyncio.run(execute())

    return run_query
