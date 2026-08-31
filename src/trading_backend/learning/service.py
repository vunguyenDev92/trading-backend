from __future__ import annotations

from datetime import datetime
from typing import Protocol

from trading_backend.contracts.v1 import (
    ForwardOutcomeLabelBatchRequest,
    ForwardOutcomeLabelBatchResponse,
    ForwardOutcomeLabelRequest,
    LearningObservationBatchRequest,
    LearningObservationBatchResponse,
    LearningObservationRequest,
    LearningReceipt,
    LearningSamplesPage,
)
from trading_backend.idempotency import (
    DuplicateEventError as DuplicateEventError,
)
from trading_backend.idempotency import (
    IdempotencyConflictError as IdempotencyConflictError,
)
from trading_backend.ingestion.service import (
    IngestionUnavailableError as IngestionUnavailableError,
)


class ObservationNotFoundError(RuntimeError):
    """A label referenced an ``observation_id`` that has not been recorded."""


class InvalidCursorError(ValueError):
    """A ``GET /v1/learning-samples`` cursor failed to decode."""


class LearningService(Protocol):
    async def ingest_observation(
        self, command: LearningObservationRequest
    ) -> LearningReceipt: ...

    async def ingest_observations_batch(
        self, command: LearningObservationBatchRequest
    ) -> LearningObservationBatchResponse: ...

    async def ingest_label(
        self, command: ForwardOutcomeLabelRequest
    ) -> LearningReceipt: ...

    async def ingest_labels_batch(
        self, command: ForwardOutcomeLabelBatchRequest
    ) -> ForwardOutcomeLabelBatchResponse: ...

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
    ) -> LearningSamplesPage: ...


class UnavailableLearningService:
    """Returned when no learning persistence backend is configured."""

    def _raise_unavailable(self) -> None:
        raise IngestionUnavailableError("ingestion persistence is not configured")

    async def ingest_observation(
        self, command: LearningObservationRequest
    ) -> LearningReceipt:
        self._raise_unavailable()
        raise AssertionError("unreachable")

    async def ingest_observations_batch(
        self, command: LearningObservationBatchRequest
    ) -> LearningObservationBatchResponse:
        self._raise_unavailable()
        raise AssertionError("unreachable")

    async def ingest_label(
        self, command: ForwardOutcomeLabelRequest
    ) -> LearningReceipt:
        self._raise_unavailable()
        raise AssertionError("unreachable")

    async def ingest_labels_batch(
        self, command: ForwardOutcomeLabelBatchRequest
    ) -> ForwardOutcomeLabelBatchResponse:
        self._raise_unavailable()
        raise AssertionError("unreachable")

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
        self._raise_unavailable()
        raise AssertionError("unreachable")


__all__ = [
    "DuplicateEventError",
    "IdempotencyConflictError",
    "IngestionUnavailableError",
    "InvalidCursorError",
    "LearningService",
    "ObservationNotFoundError",
    "UnavailableLearningService",
]
