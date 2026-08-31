from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from tests.integration.conftest import INGESTION_TOKEN
from tests.payloads import forward_outcome_label_payload, learning_observation_payload

pytestmark = pytest.mark.integration

AUTH_HEADERS = {"Authorization": f"Bearer {INGESTION_TOKEN}"}


def _record_sample(
    client: TestClient,
    *,
    symbol: str = "BTCUSDT",
    captured_at: str,
    outcome: str = "buy",
) -> None:
    observation_id = client.post(
        "/v1/learning-observations",
        json=learning_observation_payload(symbol=symbol, captured_at=captured_at),
        headers=AUTH_HEADERS,
    ).json()["resource_id"]
    label_response = client.post(
        "/v1/forward-outcome-labels",
        json=forward_outcome_label_payload(
            observation_id=observation_id, outcome=outcome
        ),
        headers=AUTH_HEADERS,
    )
    assert label_response.status_code == 201


def test_list_returns_an_empty_page_when_nothing_is_labeled(client: TestClient) -> None:
    response = client.get("/v1/learning-samples", headers=AUTH_HEADERS)

    assert response.status_code == 200
    assert response.json() == {"items": [], "next_cursor": None}


def test_an_observation_without_a_label_is_excluded(client: TestClient) -> None:
    client.post(
        "/v1/learning-observations",
        json=learning_observation_payload(),
        headers=AUTH_HEADERS,
    )

    response = client.get("/v1/learning-samples", headers=AUTH_HEADERS)

    assert response.json()["items"] == []


def test_list_returns_a_labeled_sample_with_the_joined_fields(
    client: TestClient,
) -> None:
    _record_sample(client, captured_at="2026-08-20T10:00:00Z", outcome="sell")

    response = client.get("/v1/learning-samples", headers=AUTH_HEADERS)

    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["symbol"] == "BTCUSDT"
    assert items[0]["outcome"] == "sell"
    assert items[0]["horizon_candles"] == 60
    assert "m1_features" in items[0]


def test_list_paginates_with_a_stable_keyset_cursor(client: TestClient) -> None:
    _record_sample(client, captured_at="2026-08-20T10:00:00Z")
    _record_sample(client, captured_at="2026-08-20T10:01:00Z")
    _record_sample(client, captured_at="2026-08-20T10:02:00Z")

    first_page = client.get(
        "/v1/learning-samples", params={"limit": 2}, headers=AUTH_HEADERS
    ).json()
    assert len(first_page["items"]) == 2
    assert first_page["next_cursor"] is not None
    assert [item["captured_at"] for item in first_page["items"]] == [
        "2026-08-20T10:00:00Z",
        "2026-08-20T10:01:00Z",
    ]

    second_page = client.get(
        "/v1/learning-samples",
        params={"limit": 2, "cursor": first_page["next_cursor"]},
        headers=AUTH_HEADERS,
    ).json()
    assert len(second_page["items"]) == 1
    assert second_page["items"][0]["captured_at"] == "2026-08-20T10:02:00Z"
    assert second_page["next_cursor"] is None


def test_list_filters_by_symbol(client: TestClient) -> None:
    _record_sample(client, symbol="BTCUSDT", captured_at="2026-08-20T10:00:00Z")
    _record_sample(client, symbol="ETHUSDT", captured_at="2026-08-20T10:01:00Z")

    response = client.get(
        "/v1/learning-samples", params={"symbol": "ETHUSDT"}, headers=AUTH_HEADERS
    )

    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["symbol"] == "ETHUSDT"


def test_list_rejects_a_malformed_cursor(client: TestClient) -> None:
    response = client.get(
        "/v1/learning-samples",
        params={"cursor": "not-a-valid-cursor"},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_list_requires_a_bearer_token(client: TestClient) -> None:
    response = client.get("/v1/learning-samples")

    assert response.status_code == 401
