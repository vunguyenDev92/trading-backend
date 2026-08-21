from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

import pytest
from apps.api.main import create_app
from config.settings import AppSettings
from fastapi.testclient import TestClient

from trading_backend.contracts.v1 import (
    BacktestReportRequest,
    BotCycleRequest,
    HeartbeatRequest,
    IngestionReceipt,
    OrderEventRequest,
    SignalRequest,
)
from trading_backend.contracts.v1.ingestion import ResourceType

IDEMPOTENCY_KEY = "20000000-0000-4000-8000-000000000001"
AUTH_HEADERS = {
    "Authorization": "Bearer contract-test-token",
    "Idempotency-Key": IDEMPOTENCY_KEY,
}


def common_event(event_id: str) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "bot_id": "paper-bot-01",
        "run_id": "10000000-0000-4000-8000-000000000001",
        "event_id": event_id,
        "occurred_at": "2026-08-20T10:00:00Z",
        "metadata": {"environment": "paper"},
    }


def instrument() -> dict[str, object]:
    return {
        "asset_class": "crypto",
        "venue": "binance",
        "symbol": "BTCUSDT",
        "currency": "USDT",
    }


def heartbeat_payload() -> dict[str, object]:
    return {
        **common_event("10000000-0000-4000-8000-000000000010"),
        "status": "running",
        "engine_version": "0.1.0",
        "strategy_version": "1.0.0",
    }


def bot_cycle_payload() -> dict[str, object]:
    return {
        **common_event("10000000-0000-4000-8000-000000000020"),
        "cycle_id": "10000000-0000-4000-8000-000000000021",
        "status": "completed",
        "timeframe": "1h",
        "instruments": [instrument()],
        "started_at": "2026-08-20T09:59:00Z",
        "completed_at": "2026-08-20T10:00:00Z",
        "error": None,
    }


def backtest_report_payload() -> dict[str, object]:
    return {
        **common_event("10000000-0000-4000-8000-000000000030"),
        "report_id": "10000000-0000-4000-8000-000000000031",
        "strategy_name": "trend-volatility",
        "strategy_version": "1.0.0",
        "data_started_at": "2025-01-01T00:00:00Z",
        "data_ended_at": "2026-01-01T00:00:00Z",
        "universe": [instrument()],
        "parameters": {"lookback": 20},
        "metrics": {
            "total_return": "0.12",
            "max_drawdown": "0.08",
            "sharpe_ratio": "1.2",
            "sortino_ratio": "1.5",
            "trade_count": 42,
            "win_rate": "0.55",
            "profit_factor": "1.3",
        },
        "extra_metrics": {"turnover": "2.5"},
    }


def signal_payload() -> dict[str, object]:
    return {
        **common_event("10000000-0000-4000-8000-000000000040"),
        "signal_id": "10000000-0000-4000-8000-000000000041",
        "cycle_id": "10000000-0000-4000-8000-000000000021",
        "strategy_name": "trend-volatility",
        "strategy_version": "1.0.0",
        "instrument": instrument(),
        "action": "hold",
        "confidence": "0.75",
        "reference_price": "113456.78",
        "timeframe": "1h",
        "valid_until": "2026-08-20T11:00:00Z",
        "rationale": "Trend and volatility filters disagree.",
        "evidence_ids": ["candle:2026-08-20T10:00:00Z"],
    }


def order_event_payload() -> dict[str, object]:
    return {
        **common_event("10000000-0000-4000-8000-000000000050"),
        "order_id": "10000000-0000-4000-8000-000000000051",
        "cycle_id": "10000000-0000-4000-8000-000000000021",
        "signal_id": "10000000-0000-4000-8000-000000000041",
        "broker": "binance-paper",
        "client_order_id": "paper-order-0001",
        "broker_order_id": None,
        "instrument": instrument(),
        "side": "buy",
        "order_type": "market",
        "status": "requested",
        "requested_quantity": "0.01",
        "filled_quantity": "0",
        "limit_price": None,
        "stop_price": None,
        "average_fill_price": None,
        "fee": None,
    }


class FakeIngestionService:
    def __init__(self) -> None:
        self.commands: list[object] = []

    def _receipt(
        self,
        command: object,
        resource_id: UUID,
        resource_type: ResourceType,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        self.commands.append(command)
        return IngestionReceipt(
            resource_id=resource_id,
            resource_type=resource_type,
            idempotency_key=idempotency_key,
            received_at=datetime(2026, 8, 20, 10, 0, tzinfo=UTC),
        )

    async def ingest_heartbeat(
        self,
        command: HeartbeatRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        return self._receipt(
            command,
            command.event_id,
            ResourceType.HEARTBEAT,
            idempotency_key,
        )

    async def ingest_bot_cycle(
        self,
        command: BotCycleRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        return self._receipt(
            command,
            command.cycle_id,
            ResourceType.BOT_CYCLE,
            idempotency_key,
        )

    async def ingest_backtest_report(
        self,
        command: BacktestReportRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        return self._receipt(
            command,
            command.report_id,
            ResourceType.BACKTEST_REPORT,
            idempotency_key,
        )

    async def ingest_signal(
        self,
        command: SignalRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        return self._receipt(
            command,
            command.signal_id,
            ResourceType.SIGNAL,
            idempotency_key,
        )

    async def ingest_order_event(
        self,
        command: OrderEventRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        return self._receipt(
            command,
            command.event_id,
            ResourceType.ORDER_EVENT,
            idempotency_key,
        )


PayloadFactory = Callable[[], dict[str, object]]


@pytest.mark.parametrize(
    ("path", "payload_factory", "resource_type"),
    [
        ("/v1/heartbeats", heartbeat_payload, "heartbeat"),
        ("/v1/bot-cycles", bot_cycle_payload, "bot_cycle"),
        ("/v1/backtest-reports", backtest_report_payload, "backtest_report"),
        ("/v1/signals", signal_payload, "signal"),
        ("/v1/order-events", order_event_payload, "order_event"),
    ],
)
def test_ingestion_endpoint_passes_valid_command_to_service(
    path: str,
    payload_factory: PayloadFactory,
    resource_type: str,
) -> None:
    service = FakeIngestionService()
    app = create_app(AppSettings(app_env="test"), ingestion_service=service)
    client = TestClient(app)

    response = client.post(path, json=payload_factory(), headers=AUTH_HEADERS)

    assert response.status_code == 201
    assert response.json()["resource_type"] == resource_type
    assert response.json()["idempotency_key"] == IDEMPOTENCY_KEY
    assert response.json()["status"] == "recorded"
    assert len(service.commands) == 1


def test_openapi_publishes_all_ingestion_routes_and_headers() -> None:
    client = TestClient(create_app(AppSettings(app_env="test")))

    schema = client.get("/openapi.json").json()

    assert "HTTPBearer" in schema["components"]["securitySchemes"]
    for path in (
        "/v1/heartbeats",
        "/v1/bot-cycles",
        "/v1/backtest-reports",
        "/v1/signals",
        "/v1/order-events",
    ):
        operation = schema["paths"][path]["post"]
        assert {"HTTPBearer": []} in operation["security"]
        assert any(
            parameter["in"] == "header"
            and parameter["name"] == "Idempotency-Key"
            and parameter["required"] is True
            for parameter in operation["parameters"]
        )


def test_default_ingestion_service_returns_stable_503_error() -> None:
    client = TestClient(create_app(AppSettings(app_env="test")))

    response = client.post(
        "/v1/heartbeats",
        json=heartbeat_payload(),
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 503
    assert response.json() == {
        "code": "ingestion_unavailable",
        "message": "ingestion persistence is not configured",
        "details": None,
    }


def test_ingestion_requires_bearer_token() -> None:
    client = TestClient(create_app(AppSettings(app_env="test")))

    response = client.post(
        "/v1/heartbeats",
        json=heartbeat_payload(),
        headers={"Idempotency-Key": IDEMPOTENCY_KEY},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_ingestion_requires_idempotency_key() -> None:
    client = TestClient(create_app(AppSettings(app_env="test")))

    response = client.post(
        "/v1/heartbeats",
        json=heartbeat_payload(),
        headers={"Authorization": "Bearer contract-test-token"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_ingestion_returns_validation_error_envelope() -> None:
    payload = signal_payload()
    payload["confidence"] = "1.01"
    client = TestClient(create_app(AppSettings(app_env="test")))

    response = client.post(
        "/v1/signals",
        json=payload,
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert response.json()["details"]
