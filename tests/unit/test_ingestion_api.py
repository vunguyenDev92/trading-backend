from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

import pytest
from apps.api.main import create_app
from config.settings import AppSettings, AuthSettings
from fastapi.testclient import TestClient
from tests.payloads import (
    backtest_report_payload,
    bot_cycle_payload,
    heartbeat_payload,
    order_event_payload,
    signal_payload,
)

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
INGESTION_TOKEN = "contract-test-token"  # noqa: S105
AUTH_HEADERS = {
    "Authorization": f"Bearer {INGESTION_TOKEN}",
    "Idempotency-Key": IDEMPOTENCY_KEY,
}


def ingestion_settings() -> AppSettings:
    return AppSettings(
        app_env="test",
        auth=AuthSettings(ingestion_tokens=INGESTION_TOKEN),
    )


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


class ReplayingIngestionService(FakeIngestionService):
    """Stands in for a service that recognises an already recorded key."""

    async def ingest_heartbeat(
        self,
        command: HeartbeatRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        self.commands.append(command)
        return IngestionReceipt(
            resource_id=command.event_id,
            resource_type=ResourceType.HEARTBEAT,
            status="replayed",
            idempotency_key=idempotency_key,
            received_at=datetime(2026, 8, 20, 10, 0, tzinfo=UTC),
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
    app = create_app(ingestion_settings(), ingestion_service=service)
    client = TestClient(app)

    response = client.post(path, json=payload_factory(), headers=AUTH_HEADERS)

    assert response.status_code == 201
    assert response.json()["resource_type"] == resource_type
    assert response.json()["idempotency_key"] == IDEMPOTENCY_KEY
    assert response.json()["status"] == "recorded"
    assert len(service.commands) == 1


def test_openapi_publishes_all_ingestion_routes_and_headers() -> None:
    client = TestClient(create_app(ingestion_settings()))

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
    client = TestClient(create_app(ingestion_settings()))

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
    client = TestClient(create_app(ingestion_settings()))

    response = client.post(
        "/v1/heartbeats",
        json=heartbeat_payload(),
        headers={"Idempotency-Key": IDEMPOTENCY_KEY},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_ingestion_rejects_an_unknown_bearer_token() -> None:
    client = TestClient(create_app(ingestion_settings()))

    response = client.post(
        "/v1/heartbeats",
        json=heartbeat_payload(),
        headers={
            "Authorization": "Bearer not-the-configured-token",
            "Idempotency-Key": IDEMPOTENCY_KEY,
        },
    )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_ingestion_fails_closed_when_no_token_is_configured() -> None:
    # AppSettings defaults to no configured token, which must reject every
    # request rather than accept any bearer value.
    client = TestClient(create_app(AppSettings(app_env="test")))

    response = client.post(
        "/v1/heartbeats",
        json=heartbeat_payload(),
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_ingestion_requires_idempotency_key() -> None:
    client = TestClient(create_app(ingestion_settings()))

    response = client.post(
        "/v1/heartbeats",
        json=heartbeat_payload(),
        headers={"Authorization": f"Bearer {INGESTION_TOKEN}"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_ingestion_returns_validation_error_envelope() -> None:
    payload = signal_payload()
    payload["confidence"] = "1.01"
    client = TestClient(create_app(ingestion_settings()))

    response = client.post(
        "/v1/signals",
        json=payload,
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert response.json()["details"]


def test_replayed_receipt_answers_200_instead_of_201() -> None:
    app = create_app(
        ingestion_settings(),
        ingestion_service=ReplayingIngestionService(),
    )
    client = TestClient(app)

    response = client.post(
        "/v1/heartbeats",
        json=heartbeat_payload(),
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "replayed"
