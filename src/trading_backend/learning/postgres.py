"""PostgreSQL-backed learning-pipeline persistence.

Both resources are self-idempotent: their id is derived from their own
fields (``derive_observation_id`` / ``derive_label_id``), so a retried write
-- single or inside a batch -- always targets the same row instead of
depending on a client-remembered ``Idempotency-Key``.
"""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import literal, select, tuple_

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
    LearningSample,
    LearningSamplesPage,
)
from trading_backend.contracts.v1.ingestion import ResourceType
from trading_backend.contracts.v1.learning import derive_label_id, derive_observation_id
from trading_backend.db.models import ForwardOutcomeLabel, LearningObservation
from trading_backend.db.session import SessionFactory
from trading_backend.idempotency import (
    DuplicateEventError,
    IdempotencyConflictError,
    record_with_idempotency,
)
from trading_backend.learning.service import (
    InvalidCursorError,
    ObservationNotFoundError,
)

_ERROR_TO_OUTCOME = {
    IdempotencyConflictError: BatchItemOutcome.IDEMPOTENCY_CONFLICT,
    DuplicateEventError: BatchItemOutcome.DUPLICATE_EVENT,
    ObservationNotFoundError: BatchItemOutcome.OBSERVATION_NOT_FOUND,
}


def _receipt_from_result(result: BatchItemResult) -> LearningReceipt:
    error_type = next(
        (
            exc
            for exc, outcome in _ERROR_TO_OUTCOME.items()
            if outcome == result.outcome
        ),
        None,
    )
    if error_type is not None:
        raise error_type(result.message or result.outcome.value)
    assert result.resource_id is not None
    assert result.received_at is not None
    return LearningReceipt(
        resource_id=result.resource_id,
        status="replayed"
        if result.outcome is BatchItemOutcome.REPLAYED
        else "recorded",
        received_at=result.received_at,
    )


@dataclass(frozen=True, slots=True)
class _Cursor:
    captured_at: datetime
    observation_id: UUID

    def encode(self) -> str:
        payload = {
            "captured_at": self.captured_at.isoformat(),
            "observation_id": str(self.observation_id),
        }
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("ascii")

    @classmethod
    def decode(cls, cursor: str) -> _Cursor:
        try:
            raw = base64.urlsafe_b64decode(cursor.encode("ascii"))
            payload = json.loads(raw)
            return cls(
                captured_at=datetime.fromisoformat(payload["captured_at"]),
                observation_id=UUID(payload["observation_id"]),
            )
        except (binascii.Error, ValueError, KeyError, TypeError) as error:
            raise InvalidCursorError("the cursor is malformed") from error


class PostgresLearningService:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    async def ingest_observation(
        self, command: LearningObservationRequest
    ) -> LearningReceipt:
        result = await self._ingest_observation_item(0, command)
        return _receipt_from_result(result)

    async def ingest_observations_batch(
        self, command: LearningObservationBatchRequest
    ) -> LearningObservationBatchResponse:
        results = [
            await self._ingest_observation_item(index, item)
            for index, item in enumerate(command.observations)
        ]
        return LearningObservationBatchResponse(results=results)

    async def ingest_label(
        self, command: ForwardOutcomeLabelRequest
    ) -> LearningReceipt:
        result = await self._ingest_label_item(0, command)
        return _receipt_from_result(result)

    async def ingest_labels_batch(
        self, command: ForwardOutcomeLabelBatchRequest
    ) -> ForwardOutcomeLabelBatchResponse:
        results = [
            await self._ingest_label_item(index, item)
            for index, item in enumerate(command.labels)
        ]
        return ForwardOutcomeLabelBatchResponse(results=results)

    async def _ingest_observation_item(
        self, index: int, command: LearningObservationRequest
    ) -> BatchItemResult:
        observation_id = derive_observation_id(
            symbol=command.symbol,
            captured_at=command.captured_at,
            feature_schema_version=command.feature_schema_version,
            strategy_parameter_hash=command.strategy_parameter_hash,
        )
        received_at = datetime.now(UTC)
        row = LearningObservation(
            id=observation_id,
            schema_version=command.schema_version,
            bot_id=command.bot_id,
            run_id=command.run_id,
            symbol=command.symbol,
            captured_at=command.captured_at,
            feature_schema_version=command.feature_schema_version,
            strategy_parameter_hash=command.strategy_parameter_hash,
            m1_features=_features_json(command.m1_features),
            m5_features=_features_json(command.m5_features),
            m15_features=_features_json(command.m15_features),
            h1_features=_features_json(command.h1_features),
            event_metadata=command.metadata,
            received_at=received_at,
        )
        try:
            write = await record_with_idempotency(
                self._session_factory,
                command=command,
                row=row,
                idempotency_key=observation_id,
                resource_type=ResourceType.LEARNING_OBSERVATION.value,
                resource_id=observation_id,
                received_at=received_at,
            )
        except IdempotencyConflictError as error:
            return BatchItemResult(
                index=index,
                outcome=BatchItemOutcome.IDEMPOTENCY_CONFLICT,
                message=str(error),
            )
        except DuplicateEventError as error:
            return BatchItemResult(
                index=index,
                outcome=BatchItemOutcome.DUPLICATE_EVENT,
                message=str(error),
            )
        outcome = (
            BatchItemOutcome.REPLAYED
            if write.status == "replayed"
            else BatchItemOutcome.RECORDED
        )
        return BatchItemResult(
            index=index,
            outcome=outcome,
            resource_id=write.resource_id,
            received_at=write.received_at,
        )

    async def _ingest_label_item(
        self, index: int, command: ForwardOutcomeLabelRequest
    ) -> BatchItemResult:
        async with self._session_factory() as session:
            observation = await session.get(LearningObservation, command.observation_id)
        if observation is None:
            return BatchItemResult(
                index=index,
                outcome=BatchItemOutcome.OBSERVATION_NOT_FOUND,
                message=f"observation {command.observation_id} was not found",
            )

        label_id = derive_label_id(
            observation_id=command.observation_id,
            horizon_candles=command.horizon_candles,
            label_schema_version=command.label_schema_version,
        )
        received_at = datetime.now(UTC)
        row = ForwardOutcomeLabel(
            id=label_id,
            schema_version=command.schema_version,
            bot_id=command.bot_id,
            run_id=command.run_id,
            observation_id=command.observation_id,
            label_schema_version=command.label_schema_version,
            horizon_candles=command.horizon_candles,
            atr_value=command.atr_value,
            upper_barrier=command.upper_barrier,
            lower_barrier=command.lower_barrier,
            outcome=command.outcome.value,
            ambiguous=command.ambiguous,
            resolved_at=command.resolved_at,
            event_metadata=command.metadata,
            received_at=received_at,
        )
        try:
            write = await record_with_idempotency(
                self._session_factory,
                command=command,
                row=row,
                idempotency_key=label_id,
                resource_type=ResourceType.FORWARD_OUTCOME_LABEL.value,
                resource_id=label_id,
                received_at=received_at,
            )
        except IdempotencyConflictError as error:
            return BatchItemResult(
                index=index,
                outcome=BatchItemOutcome.IDEMPOTENCY_CONFLICT,
                message=str(error),
            )
        except DuplicateEventError as error:
            return BatchItemResult(
                index=index,
                outcome=BatchItemOutcome.DUPLICATE_EVENT,
                message=str(error),
            )
        outcome = (
            BatchItemOutcome.REPLAYED
            if write.status == "replayed"
            else BatchItemOutcome.RECORDED
        )
        return BatchItemResult(
            index=index,
            outcome=outcome,
            resource_id=write.resource_id,
            received_at=write.received_at,
        )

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
        stmt = select(LearningObservation, ForwardOutcomeLabel).join(
            ForwardOutcomeLabel,
            ForwardOutcomeLabel.observation_id == LearningObservation.id,
        )
        if symbol is not None:
            stmt = stmt.where(LearningObservation.symbol == symbol)
        if captured_from is not None:
            stmt = stmt.where(LearningObservation.captured_at >= captured_from)
        if captured_to is not None:
            stmt = stmt.where(LearningObservation.captured_at <= captured_to)
        if feature_schema_version is not None:
            stmt = stmt.where(
                LearningObservation.feature_schema_version == feature_schema_version
            )
        if label_schema_version is not None:
            stmt = stmt.where(
                ForwardOutcomeLabel.label_schema_version == label_schema_version
            )
        if cursor is not None:
            position = _Cursor.decode(cursor)
            stmt = stmt.where(
                tuple_(LearningObservation.captured_at, LearningObservation.id)
                > tuple_(
                    literal(position.captured_at), literal(position.observation_id)
                )
            )
        stmt = stmt.order_by(
            LearningObservation.captured_at.asc(), LearningObservation.id.asc()
        ).limit(limit + 1)

        async with self._session_factory() as session:
            rows = (await session.execute(stmt)).all()

        has_more = len(rows) > limit
        page = rows[:limit]
        items = [_to_sample(observation, label) for observation, label in page]
        next_cursor = (
            _Cursor(
                captured_at=page[-1][0].captured_at,
                observation_id=page[-1][0].id,
            ).encode()
            if has_more and page
            else None
        )
        return LearningSamplesPage(items=items, next_cursor=next_cursor)


def _features_json(features: dict[str, Any]) -> dict[str, Any]:
    # Decimals are stored as strings inside JSONB; PostgreSQL's `numeric`
    # JSON representation would otherwise round-trip through a float.
    return {
        key: str(value) if isinstance(value, Decimal) else value
        for key, value in features.items()
    }


def _to_sample(
    observation: LearningObservation, label: ForwardOutcomeLabel
) -> LearningSample:
    return LearningSample(
        observation_id=observation.id,
        symbol=observation.symbol,
        captured_at=observation.captured_at,
        feature_schema_version=observation.feature_schema_version,
        strategy_parameter_hash=observation.strategy_parameter_hash,
        m1_features=observation.m1_features,
        m5_features=observation.m5_features,
        m15_features=observation.m15_features,
        h1_features=observation.h1_features,
        label_id=label.id,
        label_schema_version=label.label_schema_version,
        horizon_candles=label.horizon_candles,
        atr_value=label.atr_value,
        upper_barrier=label.upper_barrier,
        lower_barrier=label.lower_barrier,
        outcome=label.outcome,
        ambiguous=label.ambiguous,
        resolved_at=label.resolved_at,
    )
