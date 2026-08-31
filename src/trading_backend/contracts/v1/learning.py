"""Contracts for the live-learning pipeline: recorded feature snapshots
(``learning_observations``) and their v1 triple-barrier outcomes
(``forward_outcome_labels``).

Both resources are identified by a UUID derived deterministically from their
own fields (see ``derive_observation_id`` / ``derive_label_id``) rather than a
client-supplied ``Idempotency-Key`` header. That lets the engine's recorder
compute the same id on every attempt -- including after a restart -- without
first round-tripping to this API, which is what keeps a backend outage from
ever blocking a trade.
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import AwareDatetime, Field, JsonValue, model_validator

from trading_backend.contracts.v1.ingestion import (
    BotId,
    ContractModel,
    PositiveDecimal,
    ShortText,
)

# Fixed namespaces so `uuid5(namespace, key)` is stable across processes and
# deployments. Never change these once anything has been persisted.
OBSERVATION_ID_NAMESPACE = uuid5(NAMESPACE_URL, "trading-backend/learning-observation")
LABEL_ID_NAMESPACE = uuid5(NAMESPACE_URL, "trading-backend/forward-outcome-label")

MAX_BATCH_SIZE = 500

FeatureValue = Decimal | int | bool | str | None
FeatureMap = Annotated[dict[str, FeatureValue], Field(min_length=1)]


def derive_observation_id(
    *,
    symbol: str,
    captured_at: AwareDatetime,
    feature_schema_version: str,
    strategy_parameter_hash: str,
) -> UUID:
    """The one true id for a (symbol, candle, schema, strategy) observation.

    Deriving it from the request's own fields -- instead of trusting a
    client-generated id -- means a retried recorder attempt, even one built
    from an independently-reconstructed payload, always lands on the same
    row.
    """
    key = "|".join(
        (
            symbol,
            captured_at.isoformat(),
            feature_schema_version,
            strategy_parameter_hash,
        )
    )
    return uuid5(OBSERVATION_ID_NAMESPACE, key)


def derive_label_id(
    *,
    observation_id: UUID,
    horizon_candles: int,
    label_schema_version: str,
) -> UUID:
    key = "|".join((str(observation_id), str(horizon_candles), label_schema_version))
    return uuid5(LABEL_ID_NAMESPACE, key)


class LabelOutcome(StrEnum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


class LearningObservationRequest(ContractModel):
    schema_version: Literal["1.0"]
    bot_id: BotId
    run_id: UUID
    symbol: ShortText
    captured_at: AwareDatetime
    feature_schema_version: ShortText
    strategy_parameter_hash: ShortText
    m1_features: FeatureMap
    m5_features: FeatureMap
    m15_features: FeatureMap
    h1_features: FeatureMap
    metadata: dict[str, JsonValue] = Field(default_factory=dict)


class LearningObservationBatchRequest(ContractModel):
    observations: list[LearningObservationRequest] = Field(
        min_length=1, max_length=MAX_BATCH_SIZE
    )


class ForwardOutcomeLabelRequest(ContractModel):
    schema_version: Literal["1.0"]
    bot_id: BotId
    run_id: UUID
    observation_id: UUID
    label_schema_version: ShortText
    horizon_candles: Annotated[int, Field(gt=0)]
    atr_value: PositiveDecimal
    upper_barrier: PositiveDecimal
    lower_barrier: PositiveDecimal
    outcome: LabelOutcome
    ambiguous: bool = False
    resolved_at: AwareDatetime
    metadata: dict[str, JsonValue] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_barriers(self) -> Self:
        if self.lower_barrier >= self.upper_barrier:
            raise ValueError("lower_barrier must be below upper_barrier")
        return self


class ForwardOutcomeLabelBatchRequest(ContractModel):
    labels: list[ForwardOutcomeLabelRequest] = Field(
        min_length=1, max_length=MAX_BATCH_SIZE
    )


class LearningReceipt(ContractModel):
    resource_id: UUID
    status: Literal["recorded", "replayed"] = "recorded"
    received_at: AwareDatetime


class BatchItemOutcome(StrEnum):
    RECORDED = "recorded"
    REPLAYED = "replayed"
    IDEMPOTENCY_CONFLICT = "idempotency_conflict"
    DUPLICATE_EVENT = "duplicate_event"
    OBSERVATION_NOT_FOUND = "observation_not_found"


class BatchItemResult(ContractModel):
    index: int
    outcome: BatchItemOutcome
    resource_id: UUID | None = None
    received_at: AwareDatetime | None = None
    message: str | None = None


class LearningObservationBatchResponse(ContractModel):
    results: list[BatchItemResult]


class ForwardOutcomeLabelBatchResponse(ContractModel):
    results: list[BatchItemResult]


class LearningSample(ContractModel):
    observation_id: UUID
    symbol: ShortText
    captured_at: AwareDatetime
    feature_schema_version: ShortText
    strategy_parameter_hash: ShortText
    m1_features: FeatureMap
    m5_features: FeatureMap
    m15_features: FeatureMap
    h1_features: FeatureMap
    label_id: UUID
    label_schema_version: ShortText
    horizon_candles: int
    atr_value: PositiveDecimal
    upper_barrier: PositiveDecimal
    lower_barrier: PositiveDecimal
    outcome: LabelOutcome
    ambiguous: bool
    resolved_at: AwareDatetime


class LearningSamplesPage(ContractModel):
    items: list[LearningSample]
    next_cursor: str | None = None
