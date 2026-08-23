"""End-to-end ingestion against PostgreSQL: HTTP in, rows out."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.integration.conftest import INGESTION_TOKEN
from tests.payloads import (
    CYCLE_ID,
    HEARTBEAT_EVENT_ID,
    ORDER_EVENT_ID,
    REPORT_ID,
    SIGNAL_ID,
    backtest_report_payload,
    bot_cycle_payload,
    heartbeat_payload,
    order_event_payload,
    signal_payload,
)

pytestmark = pytest.mark.integration

KEY_A = "30000000-0000-4000-8000-00000000000a"
KEY_B = "30000000-0000-4000-8000-00000000000b"

PayloadFactory = Callable[[], dict[str, object]]

ENDPOINTS: list[tuple[str, PayloadFactory, str, str, str]] = [
    (
        "/v1/heartbeats",
        heartbeat_payload,
        "heartbeats",
        "heartbeat",
        HEARTBEAT_EVENT_ID,
    ),
    ("/v1/bot-cycles", bot_cycle_payload, "bot_cycles", "bot_cycle", CYCLE_ID),
    (
        "/v1/backtest-reports",
        backtest_report_payload,
        "backtest_reports",
        "backtest_report",
        REPORT_ID,
    ),
    ("/v1/signals", signal_payload, "signals", "signal", SIGNAL_ID),
    (
        "/v1/order-events",
        order_event_payload,
        "order_events",
        "order_event",
        ORDER_EVENT_ID,
    ),
]


def headers(idempotency_key: str = KEY_A) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {INGESTION_TOKEN}",
        "Idempotency-Key": idempotency_key,
    }


@pytest.mark.parametrize(
    ("path", "payload_factory", "table", "resource_type", "resource_id"),
    ENDPOINTS,
    ids=[endpoint[2] for endpoint in ENDPOINTS],
)
def test_every_endpoint_persists_one_row_and_one_idempotency_key(
    client: TestClient,
    query: Callable[[str], list[Any]],
    path: str,
    payload_factory: PayloadFactory,
    table: str,
    resource_type: str,
    resource_id: str,
) -> None:
    response = client.post(path, json=payload_factory(), headers=headers())

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "recorded"
    assert body["resource_type"] == resource_type
    assert body["resource_id"] == resource_id

    rows = query(f"SELECT bot_id, schema_version FROM {table}")  # noqa: S608
    assert len(rows) == 1
    assert rows[0].bot_id == "paper-bot-01"
    assert rows[0].schema_version == "1.0"

    keys = query(
        "SELECT resource_type, resource_id::text, request_fingerprint "
        "FROM ingestion_keys"
    )
    assert len(keys) == 1
    assert keys[0].resource_type == resource_type
    assert keys[0].resource_id == resource_id
    assert len(keys[0].request_fingerprint) == 64


def test_replaying_the_same_key_returns_200_and_creates_no_second_row(
    client: TestClient,
    query: Callable[[str], list[Any]],
) -> None:
    payload = signal_payload()

    first = client.post("/v1/signals", json=payload, headers=headers())
    second = client.post("/v1/signals", json=payload, headers=headers())

    assert first.status_code == 201
    assert first.json()["status"] == "recorded"

    assert second.status_code == 200
    assert second.json()["status"] == "replayed"
    # A replay must repeat the original receipt, not mint a new one.
    assert second.json()["resource_id"] == first.json()["resource_id"]
    assert second.json()["received_at"] == first.json()["received_at"]

    assert len(query("SELECT event_id FROM signals")) == 1
    assert len(query("SELECT idempotency_key FROM ingestion_keys")) == 1


def test_reusing_a_key_with_a_different_payload_returns_409_conflict(
    client: TestClient,
    query: Callable[[str], list[Any]],
) -> None:
    first = client.post("/v1/signals", json=signal_payload(), headers=headers())
    assert first.status_code == 201

    changed = signal_payload()
    changed["confidence"] = "0.90"
    conflict = client.post("/v1/signals", json=changed, headers=headers())

    assert conflict.status_code == 409
    assert conflict.json()["code"] == "idempotency_conflict"
    # The original row is untouched.
    rows = query("SELECT confidence FROM signals")
    assert len(rows) == 1
    assert rows[0].confidence == Decimal("0.75")


def test_resubmitting_an_event_under_a_new_key_returns_409_duplicate_event(
    client: TestClient,
    query: Callable[[str], list[Any]],
) -> None:
    payload = heartbeat_payload()

    first = client.post("/v1/heartbeats", json=payload, headers=headers(KEY_A))
    duplicate = client.post("/v1/heartbeats", json=payload, headers=headers(KEY_B))

    assert first.status_code == 201
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "duplicate_event"

    assert len(query("SELECT event_id FROM heartbeats")) == 1
    # The losing key must not be recorded, otherwise a later retry with that
    # key would replay a receipt for a row that was never written.
    assert len(query("SELECT idempotency_key FROM ingestion_keys")) == 1


def test_decimal_precision_survives_the_round_trip(
    client: TestClient,
    query: Callable[[str], list[Any]],
) -> None:
    payload = signal_payload()
    payload["reference_price"] = "113456.789012345678"
    payload["confidence"] = "0.123456789012"

    response = client.post("/v1/signals", json=payload, headers=headers())

    assert response.status_code == 201, response.text
    rows = query("SELECT reference_price, confidence FROM signals")
    assert len(rows) == 1
    # Exact equality: a float round trip would lose the trailing digits.
    assert rows[0].reference_price == Decimal("113456.789012345678")
    assert rows[0].confidence == Decimal("0.123456789012")


def test_instrument_and_metadata_are_stored_as_queryable_columns(
    client: TestClient,
    query: Callable[[str], list[Any]],
) -> None:
    response = client.post("/v1/signals", json=signal_payload(), headers=headers())
    assert response.status_code == 201

    rows = query(
        "SELECT symbol, venue, asset_class, currency, action, "
        "metadata->>'environment' AS environment, "
        "evidence_ids->>0 AS first_evidence_id "
        "FROM signals"
    )
    assert len(rows) == 1
    assert rows[0].symbol == "BTCUSDT"
    assert rows[0].venue == "binance"
    assert rows[0].asset_class == "crypto"
    assert rows[0].currency == "USDT"
    assert rows[0].action == "hold"
    assert rows[0].environment == "paper"
    assert rows[0].first_evidence_id == "candle:2026-08-20T10:00:00Z"


def test_backtest_metrics_are_flattened_into_numeric_columns(
    client: TestClient,
    query: Callable[[str], list[Any]],
) -> None:
    response = client.post(
        "/v1/backtest-reports",
        json=backtest_report_payload(),
        headers=headers(),
    )
    assert response.status_code == 201

    rows = query(
        "SELECT total_return, max_drawdown, sharpe_ratio, trade_count, "
        "win_rate, profit_factor, extra_metrics->>'turnover' AS turnover "
        "FROM backtest_reports"
    )
    assert len(rows) == 1
    assert rows[0].total_return == Decimal("0.12")
    assert rows[0].max_drawdown == Decimal("0.08")
    assert rows[0].sharpe_ratio == Decimal("1.2")
    assert rows[0].trade_count == 42
    assert rows[0].win_rate == Decimal("0.55")
    assert rows[0].profit_factor == Decimal("1.3")
    # Decimals inside JSONB are stored as strings to avoid a float round trip.
    assert rows[0].turnover == "2.5"


def test_an_unknown_token_is_rejected_before_touching_the_database(
    client: TestClient,
    query: Callable[[str], list[Any]],
) -> None:
    response = client.post(
        "/v1/heartbeats",
        json=heartbeat_payload(),
        headers={
            "Authorization": "Bearer wrong-token",
            "Idempotency-Key": KEY_A,
        },
    )

    assert response.status_code == 401
    assert query("SELECT event_id FROM heartbeats") == []
    assert query("SELECT idempotency_key FROM ingestion_keys") == []
