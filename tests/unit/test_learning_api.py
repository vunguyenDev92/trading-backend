from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from apps.api.main import create_app
from config.settings import AppSettings, AuthSettings
from fastapi.testclient import TestClient
from tests.payloads import forward_outcome_label_payload, learning_observation_payload

from trading_backend.contracts.v1 import (
    BatchItemOutcome,
    BatchItemResult,
    ForwardOutcomeLabelBatchRequest,
    ForwardOutcomeLabelBatchResponse,
    ForwardOutcomeLabelRequest,
    LearningObservationBatchRequest,
    LearningObservationBatchResponse,
    LearningObservationRequest,
    LearningReceipt,
    LearningSamplesPage,
)
from trading_backend.contracts.v1.learning import MAX_BATCH_SIZE
from trading_backend.learning import (
    IngestionUnavailableError,
    ObservationNotFoundError,
    UnavailableLearningService,
)

LEARNING_TOKEN = "learning-test-token"  # noqa: S105
AUTH_HEADERS = {"Authorization": f"Bearer {LEARNING_TOKEN}"}
FIXED_TIME = datetime(2026, 8, 20, 10, 0, tzinfo=UTC)
OBSERVATION_ID = "20000000-0000-4000-8000-000000000001"


def learning_settings() -> AppSettings:
    return AppSettings(
        app_env="test", auth=AuthSettings(ingestion_tokens=LEARNING_TOKEN)
    )


class FakeLearningService:
    def __init__(self) -> None:
        self.observations: list[LearningObservationRequest] = []
        self.labels: list[ForwardOutcomeLabelRequest] = []
        self.list_calls: list[dict[str, object]] = []

    async def ingest_observation(
        self, command: LearningObservationRequest
    ) -> LearningReceipt:
        self.observations.append(command)
        return LearningReceipt(resource_id=uuid4(), received_at=FIXED_TIME)

    async def ingest_observations_batch(
        self, command: LearningObservationBatchRequest
    ) -> LearningObservationBatchResponse:
        results = []
        for index, item in enumerate(command.observations):
            self.observations.append(item)
            results.append(
                BatchItemResult(
                    index=index,
                    outcome=BatchItemOutcome.RECORDED,
                    resource_id=uuid4(),
                    received_at=FIXED_TIME,
                )
            )
        return LearningObservationBatchResponse(results=results)

    async def ingest_label(
        self, command: ForwardOutcomeLabelRequest
    ) -> LearningReceipt:
        self.labels.append(command)
        return LearningReceipt(resource_id=uuid4(), received_at=FIXED_TIME)

    async def ingest_labels_batch(
        self, command: ForwardOutcomeLabelBatchRequest
    ) -> ForwardOutcomeLabelBatchResponse:
        results = []
        for index, item in enumerate(command.labels):
            self.labels.append(item)
            results.append(
                BatchItemResult(
                    index=index,
                    outcome=BatchItemOutcome.RECORDED,
                    resource_id=uuid4(),
                    received_at=FIXED_TIME,
                )
            )
        return ForwardOutcomeLabelBatchResponse(results=results)

    async def list_samples(
        self,
        *,
        symbol: str | None,
        captured_from: datetime | None,
        captured_to: datetime | None,
        feature_schema_version: str | None,
        label_schema_version: str | None,
        cursor: str | None,
        limit: int,
    ) -> LearningSamplesPage:
        self.list_calls.append(
            {
                "symbol": symbol,
                "captured_from": captured_from,
                "captured_to": captured_to,
                "feature_schema_version": feature_schema_version,
                "label_schema_version": label_schema_version,
                "cursor": cursor,
                "limit": limit,
            }
        )
        return LearningSamplesPage(items=[], next_cursor=None)


class NotFoundLearningService(FakeLearningService):
    async def ingest_label(
        self, command: ForwardOutcomeLabelRequest
    ) -> LearningReceipt:
        raise ObservationNotFoundError(
            f"observation {command.observation_id} not found"
        )


def test_ingest_learning_observation_passes_command_to_service() -> None:
    service = FakeLearningService()
    client = TestClient(create_app(learning_settings(), learning_service=service))

    response = client.post(
        "/v1/learning-observations",
        json=learning_observation_payload(),
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 201
    assert response.json()["status"] == "recorded"
    assert len(service.observations) == 1


def test_ingest_learning_observations_batch() -> None:
    service = FakeLearningService()
    client = TestClient(create_app(learning_settings(), learning_service=service))

    payload = {
        "observations": [
            learning_observation_payload(symbol="BTCUSDT"),
            learning_observation_payload(symbol="ETHUSDT"),
        ]
    }
    response = client.post(
        "/v1/learning-observations/batch", json=payload, headers=AUTH_HEADERS
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body["results"]) == 2
    assert all(item["outcome"] == "recorded" for item in body["results"])
    assert len(service.observations) == 2


def test_learning_observations_batch_rejects_more_than_max_items() -> None:
    service = FakeLearningService()
    client = TestClient(create_app(learning_settings(), learning_service=service))

    payload = {
        "observations": [
            learning_observation_payload() for _ in range(MAX_BATCH_SIZE + 1)
        ]
    }
    response = client.post(
        "/v1/learning-observations/batch", json=payload, headers=AUTH_HEADERS
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_ingest_forward_outcome_label_passes_command_to_service() -> None:
    service = FakeLearningService()
    client = TestClient(create_app(learning_settings(), learning_service=service))

    response = client.post(
        "/v1/forward-outcome-labels",
        json=forward_outcome_label_payload(observation_id=OBSERVATION_ID),
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 201
    assert len(service.labels) == 1


def test_ingest_forward_outcome_labels_batch() -> None:
    service = FakeLearningService()
    client = TestClient(create_app(learning_settings(), learning_service=service))

    payload = {
        "labels": [
            forward_outcome_label_payload(observation_id=OBSERVATION_ID, outcome="buy"),
            forward_outcome_label_payload(
                observation_id=OBSERVATION_ID, outcome="sell"
            ),
        ]
    }
    response = client.post(
        "/v1/forward-outcome-labels/batch", json=payload, headers=AUTH_HEADERS
    )

    assert response.status_code == 200
    assert len(response.json()["results"]) == 2


def test_label_for_an_unknown_observation_returns_404() -> None:
    client = TestClient(
        create_app(learning_settings(), learning_service=NotFoundLearningService())
    )

    response = client.post(
        "/v1/forward-outcome-labels",
        json=forward_outcome_label_payload(observation_id=OBSERVATION_ID),
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 404
    assert response.json()["code"] == "observation_not_found"


def test_list_learning_samples_passes_filters_to_service() -> None:
    service = FakeLearningService()
    client = TestClient(create_app(learning_settings(), learning_service=service))

    response = client.get(
        "/v1/learning-samples",
        params={
            "symbol": "BTCUSDT",
            "feature_schema_version": "1.0",
            "limit": 50,
        },
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == {"items": [], "next_cursor": None}
    assert service.list_calls[0]["symbol"] == "BTCUSDT"
    assert service.list_calls[0]["feature_schema_version"] == "1.0"
    assert service.list_calls[0]["limit"] == 50


def test_list_learning_samples_rejects_a_limit_above_the_maximum() -> None:
    service = FakeLearningService()
    client = TestClient(create_app(learning_settings(), learning_service=service))

    response = client.get(
        "/v1/learning-samples", params={"limit": 100_000}, headers=AUTH_HEADERS
    )

    assert response.status_code == 422


def test_learning_endpoints_require_a_bearer_token() -> None:
    client = TestClient(create_app(learning_settings()))

    response = client.post(
        "/v1/learning-observations", json=learning_observation_payload()
    )

    assert response.status_code == 401


def test_default_learning_service_returns_stable_503_error() -> None:
    client = TestClient(create_app(learning_settings()))

    response = client.post(
        "/v1/learning-observations",
        json=learning_observation_payload(),
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 503
    assert response.json()["code"] == "ingestion_unavailable"


def test_openapi_publishes_all_learning_routes() -> None:
    client = TestClient(create_app(learning_settings()))

    schema = client.get("/openapi.json").json()

    for path, method in (
        ("/v1/learning-observations", "post"),
        ("/v1/learning-observations/batch", "post"),
        ("/v1/forward-outcome-labels", "post"),
        ("/v1/forward-outcome-labels/batch", "post"),
        ("/v1/learning-samples", "get"),
    ):
        operation = schema["paths"][path][method]
        assert {"HTTPBearer": []} in operation["security"]


async def test_unavailable_learning_service_raises_for_every_method() -> None:
    service = UnavailableLearningService()

    with pytest.raises(IngestionUnavailableError):
        await service.ingest_observation(
            LearningObservationRequest.model_validate(learning_observation_payload())
        )
