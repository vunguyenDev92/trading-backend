"""HTTP -> PostgreSQL tests for the learning-pipeline endpoints.

Both resources are self-idempotent (the id is derived from the payload's own
fields), so there is no ``Idempotency-Key`` header here -- see
``trading_backend.contracts.v1.learning``.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.integration.conftest import INGESTION_TOKEN
from tests.payloads import forward_outcome_label_payload, learning_observation_payload

pytestmark = pytest.mark.integration

AUTH_HEADERS = {"Authorization": f"Bearer {INGESTION_TOKEN}"}


def test_observation_persists_one_row_and_one_idempotency_key(
    client: TestClient, query: Callable[[str], list[Any]]
) -> None:
    response = client.post(
        "/v1/learning-observations",
        json=learning_observation_payload(),
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 201
    assert response.json()["status"] == "recorded"

    rows = query("SELECT symbol, feature_schema_version FROM learning_observations")
    assert len(rows) == 1
    assert rows[0].symbol == "BTCUSDT"

    keys = query(
        "SELECT resource_type FROM ingestion_keys "
        "WHERE resource_type = 'learning_observation'"
    )
    assert len(keys) == 1


def test_replaying_the_same_observation_returns_200_and_creates_no_second_row(
    client: TestClient, query: Callable[[str], list[Any]]
) -> None:
    payload = learning_observation_payload()

    first = client.post("/v1/learning-observations", json=payload, headers=AUTH_HEADERS)
    second = client.post(
        "/v1/learning-observations", json=payload, headers=AUTH_HEADERS
    )

    assert first.status_code == 201
    assert first.json()["status"] == "recorded"
    assert second.status_code == 200
    assert second.json()["status"] == "replayed"
    assert second.json()["resource_id"] == first.json()["resource_id"]

    rows = query("SELECT id FROM learning_observations")
    assert len(rows) == 1


def test_a_different_payload_for_the_same_derived_id_returns_409_conflict(
    client: TestClient, query: Callable[[str], list[Any]]
) -> None:
    first_payload = learning_observation_payload()
    conflicting_payload = {
        **first_payload,
        "m1_features": {"return_1": "0.9999", "range_pct": "0.9999"},
    }

    first = client.post(
        "/v1/learning-observations", json=first_payload, headers=AUTH_HEADERS
    )
    second = client.post(
        "/v1/learning-observations", json=conflicting_payload, headers=AUTH_HEADERS
    )

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["code"] == "idempotency_conflict"

    rows = query("SELECT m1_features FROM learning_observations")
    assert len(rows) == 1


def test_observations_batch_persists_every_item(
    client: TestClient, query: Callable[[str], list[Any]]
) -> None:
    payload = {
        "observations": [
            learning_observation_payload(symbol="BTCUSDT"),
            learning_observation_payload(symbol="ETHUSDT"),
            learning_observation_payload(symbol="XRPUSDT"),
        ]
    }

    response = client.post(
        "/v1/learning-observations/batch", json=payload, headers=AUTH_HEADERS
    )

    assert response.status_code == 200
    results = response.json()["results"]
    assert [item["outcome"] for item in results] == ["recorded", "recorded", "recorded"]

    rows = query("SELECT symbol FROM learning_observations ORDER BY symbol")
    assert [row.symbol for row in rows] == ["BTCUSDT", "ETHUSDT", "XRPUSDT"]


def test_label_for_an_unrecorded_observation_returns_404(client: TestClient) -> None:
    response = client.post(
        "/v1/forward-outcome-labels",
        json=forward_outcome_label_payload(
            observation_id="20000000-0000-4000-8000-000000000099"
        ),
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 404
    assert response.json()["code"] == "observation_not_found"


def test_label_persists_one_row_referencing_its_observation(
    client: TestClient, query: Callable[[str], list[Any]]
) -> None:
    observation_response = client.post(
        "/v1/learning-observations",
        json=learning_observation_payload(),
        headers=AUTH_HEADERS,
    )
    observation_id = observation_response.json()["resource_id"]

    label_response = client.post(
        "/v1/forward-outcome-labels",
        json=forward_outcome_label_payload(
            observation_id=observation_id, outcome="buy"
        ),
        headers=AUTH_HEADERS,
    )

    assert label_response.status_code == 201
    rows = query(
        f"SELECT observation_id, outcome, ambiguous FROM forward_outcome_labels "  # noqa: S608
        f"WHERE observation_id = '{observation_id}'"
    )
    assert len(rows) == 1
    assert rows[0].outcome == "buy"
    assert rows[0].ambiguous is False


def test_a_second_label_for_the_same_observation_returns_409_duplicate_event(
    client: TestClient, query: Callable[[str], list[Any]]
) -> None:
    observation_response = client.post(
        "/v1/learning-observations",
        json=learning_observation_payload(),
        headers=AUTH_HEADERS,
    )
    observation_id = observation_response.json()["resource_id"]

    first = client.post(
        "/v1/forward-outcome-labels",
        json=forward_outcome_label_payload(
            observation_id=observation_id, horizon_candles=60
        ),
        headers=AUTH_HEADERS,
    )
    second = client.post(
        "/v1/forward-outcome-labels",
        json=forward_outcome_label_payload(
            observation_id=observation_id, horizon_candles=30
        ),
        headers=AUTH_HEADERS,
    )

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["code"] == "duplicate_event"

    rows = query("SELECT id FROM forward_outcome_labels")
    assert len(rows) == 1


def test_labels_batch_persists_every_item(
    client: TestClient, query: Callable[[str], list[Any]]
) -> None:
    first_observation = client.post(
        "/v1/learning-observations",
        json=learning_observation_payload(symbol="BTCUSDT"),
        headers=AUTH_HEADERS,
    ).json()["resource_id"]
    second_observation = client.post(
        "/v1/learning-observations",
        json=learning_observation_payload(symbol="ETHUSDT"),
        headers=AUTH_HEADERS,
    ).json()["resource_id"]

    payload = {
        "labels": [
            forward_outcome_label_payload(
                observation_id=first_observation, outcome="buy"
            ),
            forward_outcome_label_payload(
                observation_id=second_observation, outcome="sell"
            ),
        ]
    }
    response = client.post(
        "/v1/forward-outcome-labels/batch", json=payload, headers=AUTH_HEADERS
    )

    assert response.status_code == 200
    assert [item["outcome"] for item in response.json()["results"]] == [
        "recorded",
        "recorded",
    ]
    rows = query("SELECT outcome FROM forward_outcome_labels ORDER BY outcome")
    assert [row.outcome for row in rows] == ["buy", "sell"]


def test_an_ambiguous_label_is_persisted_with_the_flag_set(
    client: TestClient, query: Callable[[str], list[Any]]
) -> None:
    observation_id = client.post(
        "/v1/learning-observations",
        json=learning_observation_payload(),
        headers=AUTH_HEADERS,
    ).json()["resource_id"]

    response = client.post(
        "/v1/forward-outcome-labels",
        json=forward_outcome_label_payload(
            observation_id=observation_id, outcome="hold", ambiguous=True
        ),
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 201
    rows = query("SELECT ambiguous FROM forward_outcome_labels")
    assert rows[0].ambiguous is True


def test_decimal_precision_survives_the_round_trip(
    client: TestClient, query: Callable[[str], list[Any]]
) -> None:
    observation_id = client.post(
        "/v1/learning-observations",
        json=learning_observation_payload(),
        headers=AUTH_HEADERS,
    ).json()["resource_id"]

    payload = {
        **forward_outcome_label_payload(observation_id=observation_id),
        "atr_value": "0.123456789012",
        "upper_barrier": "113456.789012345678",
        "lower_barrier": "113000.000000000001",
    }
    response = client.post(
        "/v1/forward-outcome-labels", json=payload, headers=AUTH_HEADERS
    )

    assert response.status_code == 201
    rows = query(
        "SELECT atr_value, upper_barrier, lower_barrier FROM forward_outcome_labels"
    )
    assert rows[0].atr_value == Decimal("0.123456789012")
    assert rows[0].upper_barrier == Decimal("113456.789012345678")
    assert rows[0].lower_barrier == Decimal("113000.000000000001")


def test_an_unknown_token_is_rejected_before_touching_the_database(
    client: TestClient, query: Callable[[str], list[Any]]
) -> None:
    response = client.post(
        "/v1/learning-observations",
        json=learning_observation_payload(),
        headers={"Authorization": "Bearer not-the-configured-token"},
    )

    assert response.status_code == 401
    assert query("SELECT id FROM learning_observations") == []
