from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic import ValidationError
from tests.payloads import forward_outcome_label_payload, learning_observation_payload

from trading_backend.contracts.v1 import (
    ForwardOutcomeLabelRequest,
    LabelOutcome,
    LearningObservationRequest,
)
from trading_backend.contracts.v1.learning import derive_label_id, derive_observation_id

OBSERVATION_ID = "20000000-0000-4000-8000-000000000001"


def test_learning_observation_accepts_a_valid_payload() -> None:
    command = LearningObservationRequest.model_validate(learning_observation_payload())
    encoded = command.model_dump(mode="json")

    assert encoded["symbol"] == "BTCUSDT"
    assert encoded["m1_features"]["return_1"] == "0.0012"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("symbol", ""),
        ("feature_schema_version", ""),
        ("strategy_parameter_hash", ""),
        ("m1_features", {}),
        ("m5_features", {}),
        ("captured_at", "2026-08-20"),
        ("schema_version", "2.0"),
    ],
)
def test_learning_observation_rejects_invalid_fields(field: str, value: object) -> None:
    payload = {**learning_observation_payload(), field: value}
    with pytest.raises(ValidationError):
        LearningObservationRequest.model_validate(payload)


def test_learning_observation_rejects_unknown_fields() -> None:
    payload = {**learning_observation_payload(), "unexpected": "field"}
    with pytest.raises(ValidationError):
        LearningObservationRequest.model_validate(payload)


def test_observation_id_is_deterministic_and_symbol_sensitive() -> None:
    captured_at = datetime(2026, 8, 20, 10, 0, tzinfo=UTC)
    first = derive_observation_id(
        symbol="BTCUSDT",
        captured_at=captured_at,
        feature_schema_version="1.0",
        strategy_parameter_hash="hash-a",
    )
    second = derive_observation_id(
        symbol="BTCUSDT",
        captured_at=captured_at,
        feature_schema_version="1.0",
        strategy_parameter_hash="hash-a",
    )
    different_symbol = derive_observation_id(
        symbol="ETHUSDT",
        captured_at=captured_at,
        feature_schema_version="1.0",
        strategy_parameter_hash="hash-a",
    )

    assert first == second
    assert first != different_symbol


def test_forward_outcome_label_accepts_a_valid_payload() -> None:
    payload = forward_outcome_label_payload(observation_id=OBSERVATION_ID)
    command = ForwardOutcomeLabelRequest.model_validate(payload)

    assert command.outcome is LabelOutcome.BUY
    assert command.ambiguous is False


@pytest.mark.parametrize("outcome", ["buy", "sell", "hold"])
def test_forward_outcome_label_accepts_every_outcome(outcome: str) -> None:
    payload = forward_outcome_label_payload(
        observation_id=OBSERVATION_ID, outcome=outcome
    )
    command = ForwardOutcomeLabelRequest.model_validate(payload)

    assert command.outcome == LabelOutcome(outcome)


def test_forward_outcome_label_rejects_an_unknown_outcome() -> None:
    payload = forward_outcome_label_payload(
        observation_id=OBSERVATION_ID, outcome="close"
    )
    with pytest.raises(ValidationError):
        ForwardOutcomeLabelRequest.model_validate(payload)


def test_forward_outcome_label_rejects_inverted_barriers() -> None:
    payload = {
        **forward_outcome_label_payload(observation_id=OBSERVATION_ID),
        "upper_barrier": "113300.00",
        "lower_barrier": "113600.00",
    }
    with pytest.raises(ValidationError):
        ForwardOutcomeLabelRequest.model_validate(payload)


def test_forward_outcome_label_rejects_unknown_fields() -> None:
    payload = {
        **forward_outcome_label_payload(observation_id=OBSERVATION_ID),
        "unexpected": "field",
    }
    with pytest.raises(ValidationError):
        ForwardOutcomeLabelRequest.model_validate(payload)


def test_label_id_is_deterministic_and_horizon_sensitive() -> None:
    observation_id = UUID(OBSERVATION_ID)
    first = derive_label_id(
        observation_id=observation_id, horizon_candles=60, label_schema_version="1.0"
    )
    second = derive_label_id(
        observation_id=observation_id, horizon_candles=60, label_schema_version="1.0"
    )
    different_horizon = derive_label_id(
        observation_id=observation_id, horizon_candles=30, label_schema_version="1.0"
    )

    assert first == second
    assert first != different_horizon
