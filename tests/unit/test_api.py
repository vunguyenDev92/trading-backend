import asyncio
from pathlib import Path
from typing import cast

from apps.api.main import create_app
from config.settings import (
    AppSettings,
    DatabaseSettings,
    ProviderSettings,
    StorageSettings,
)
from fastapi.testclient import TestClient

from trading_backend.bootstrap import AppContainer


def test_health_endpoint() -> None:
    app = create_app(AppSettings(app_env="test"))
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "trading-backend"}


def test_ready_endpoint() -> None:
    app = create_app(AppSettings(app_env="test"))
    client = TestClient(app)

    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "storage": "InMemoryStorage",
    }


def test_bot_status_endpoint_reads_shared_storage(tmp_path: Path) -> None:
    app = create_app(
        AppSettings(
            app_env="test",
            providers=ProviderSettings(storage="json_file"),
            storage=StorageSettings(path=str(tmp_path)),
        )
    )
    container = cast(AppContainer, app.state.container)
    asyncio.run(container.storage.save("bot/status", {"state": "idle"}))
    client = TestClient(app)

    response = client.get("/bot/status")

    assert response.status_code == 200
    assert response.json() == {"state": "idle"}


def test_latest_order_endpoint_returns_404_when_missing() -> None:
    app = create_app(AppSettings(app_env="test"))
    client = TestClient(app)

    response = client.get("/orders/latest")

    assert response.status_code == 404


def test_ready_endpoint_reports_not_ready_when_the_database_is_unreachable() -> None:
    app = create_app(
        AppSettings(
            app_env="test",
            providers=ProviderSettings(ingestion="postgres"),
            # An unroutable port: the connection attempt fails fast instead of
            # depending on a real (or reachable) PostgreSQL instance.
            database=DatabaseSettings(
                dsn="postgresql+asyncpg://trading:trading@127.0.0.1:1/trading"
            ),
        )
    )
    client = TestClient(app)

    response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "storage": "InMemoryStorage",
        "database": "unreachable",
    }
