"""Read APIs backed by PostgreSQL: HTTP in via ingestion, HTTP out via reads."""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from tests.integration.conftest import INGESTION_TOKEN
from tests.payloads import (
    bot_cycle_payload,
    heartbeat_payload,
    order_event_payload,
    signal_payload,
)

pytestmark = pytest.mark.integration

KEY = "40000000-0000-4000-8000-000000000001"


def headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {INGESTION_TOKEN}",
        "Idempotency-Key": KEY,
    }


def test_bot_status_reflects_the_latest_ingested_heartbeat(
    client: TestClient,
) -> None:
    assert client.get("/bot/status").status_code == 404

    response = client.post(
        "/v1/heartbeats", json=heartbeat_payload(), headers=headers()
    )
    assert response.status_code == 201

    body = client.get("/bot/status").json()
    assert body["status"] == "running"
    assert body["bot_id"] == "paper-bot-01"
    assert body["engine_version"] == "0.1.0"


def test_latest_bot_cycle_reflects_the_latest_ingested_cycle(
    client: TestClient,
) -> None:
    assert client.get("/bot/cycles/latest").status_code == 404

    response = client.post(
        "/v1/bot-cycles", json=bot_cycle_payload(), headers=headers()
    )
    assert response.status_code == 201

    body = client.get("/bot/cycles/latest").json()
    assert body["status"] == "completed"
    assert body["timeframe"] == "1h"
    assert body["bot_id"] == "paper-bot-01"


def test_latest_signal_reflects_the_latest_ingested_signal(
    client: TestClient,
) -> None:
    assert client.get("/signals/latest").status_code == 404

    response = client.post("/v1/signals", json=signal_payload(), headers=headers())
    assert response.status_code == 201

    body = client.get("/signals/latest").json()
    assert body["action"] == "hold"
    # NUMERIC(38, 18) pads to the column's scale, so compare by value.
    assert Decimal(body["reference_price"]) == Decimal("113456.78")
    assert body["symbol"] == "BTCUSDT"


def test_latest_order_event_reflects_the_latest_ingested_order(
    client: TestClient,
) -> None:
    assert client.get("/orders/latest").status_code == 404

    response = client.post(
        "/v1/order-events", json=order_event_payload(), headers=headers()
    )
    assert response.status_code == 201

    body = client.get("/orders/latest").json()
    assert body["status"] == "requested"
    assert body["side"] == "buy"
    assert Decimal(body["requested_quantity"]) == Decimal("0.01")


def test_ready_reports_the_database_as_ok(client: TestClient) -> None:
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["database"] == "ok"
