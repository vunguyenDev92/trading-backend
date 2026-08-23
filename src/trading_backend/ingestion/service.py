from __future__ import annotations

from typing import NoReturn, Protocol
from uuid import UUID

from trading_backend.contracts.v1 import (
    BacktestReportRequest,
    BotCycleRequest,
    HeartbeatRequest,
    IngestionReceipt,
    OrderEventRequest,
    SignalRequest,
)


class IngestionUnavailableError(RuntimeError):
    """Raised while the ingestion persistence service is not configured."""


class IdempotencyConflictError(RuntimeError):
    """The Idempotency-Key was replayed with a different request payload."""


class DuplicateEventError(RuntimeError):
    """The event_id was already recorded under a different Idempotency-Key."""


class IngestionService(Protocol):
    async def ingest_heartbeat(
        self,
        command: HeartbeatRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt: ...

    async def ingest_bot_cycle(
        self,
        command: BotCycleRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt: ...

    async def ingest_backtest_report(
        self,
        command: BacktestReportRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt: ...

    async def ingest_signal(
        self,
        command: SignalRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt: ...

    async def ingest_order_event(
        self,
        command: OrderEventRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt: ...


class UnavailableIngestionService:
    async def ingest_heartbeat(
        self,
        command: HeartbeatRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        self._raise_unavailable()

    async def ingest_bot_cycle(
        self,
        command: BotCycleRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        self._raise_unavailable()

    async def ingest_backtest_report(
        self,
        command: BacktestReportRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        self._raise_unavailable()

    async def ingest_signal(
        self,
        command: SignalRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        self._raise_unavailable()

    async def ingest_order_event(
        self,
        command: OrderEventRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        self._raise_unavailable()

    @staticmethod
    def _raise_unavailable() -> NoReturn:
        raise IngestionUnavailableError("ingestion persistence is not configured")
