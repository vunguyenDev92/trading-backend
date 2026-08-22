"""PostgreSQL-backed ingestion with idempotent writes.

Every write records two rows in one transaction: the event itself and a row in
``ingestion_keys``. That ledger is what makes a retry safe:

* unknown key                     -> insert, return ``recorded`` (HTTP 201)
* known key, same fingerprint     -> return ``replayed`` (HTTP 200)
* known key, different payload    -> ``IdempotencyConflictError`` (HTTP 409)
* known event_id, different key   -> ``DuplicateEventError`` (HTTP 409)
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from trading_backend.contracts.v1 import (
    BacktestReportRequest,
    BotCycleRequest,
    HeartbeatRequest,
    IngestionReceipt,
    OrderEventRequest,
    SignalRequest,
)
from trading_backend.contracts.v1.ingestion import (
    IngestionEvent,
    Instrument,
    ResourceType,
)
from trading_backend.db.models import (
    BacktestReport,
    Base,
    BotCycle,
    Heartbeat,
    IngestionKey,
    OrderEvent,
    Signal,
)
from trading_backend.db.session import SessionFactory
from trading_backend.ingestion.service import (
    DuplicateEventError,
    IdempotencyConflictError,
)


def request_fingerprint(command: BaseModel) -> str:
    """SHA-256 over the canonical JSON body.

    Key ordering and separators are pinned so that a semantically identical
    retry always produces the same digest.
    """
    payload = command.model_dump(mode="json")
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _event_columns(command: IngestionEvent, received_at: datetime) -> dict[str, Any]:
    return {
        "event_id": command.event_id,
        "schema_version": command.schema_version,
        "bot_id": command.bot_id,
        "run_id": command.run_id,
        "occurred_at": command.occurred_at,
        "event_metadata": command.metadata,
        "received_at": received_at,
    }


def _instrument_columns(instrument: Instrument) -> dict[str, Any]:
    return {
        "asset_class": instrument.asset_class.value,
        "venue": instrument.venue,
        "symbol": instrument.symbol,
        "currency": instrument.currency,
    }


def _instruments_json(instruments: list[Instrument]) -> list[dict[str, Any]]:
    return [instrument.model_dump(mode="json") for instrument in instruments]


def _decimal_map_json(values: dict[str, Decimal]) -> dict[str, str]:
    # Decimals are stored as strings inside JSONB; PostgreSQL's `numeric` JSON
    # representation would otherwise round-trip through a float.
    return {key: str(value) for key, value in values.items()}


def _replay_receipt(existing: IngestionKey, fingerprint: str) -> IngestionReceipt:
    if existing.request_fingerprint != fingerprint:
        raise IdempotencyConflictError(
            "the idempotency key was already used with a different payload"
        )
    return IngestionReceipt(
        resource_id=existing.resource_id,
        resource_type=ResourceType(existing.resource_type),
        status="replayed",
        idempotency_key=existing.idempotency_key,
        received_at=existing.received_at,
    )


class PostgresIngestionService:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    async def ingest_heartbeat(
        self,
        command: HeartbeatRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        received_at = datetime.now(UTC)
        row = Heartbeat(
            **_event_columns(command, received_at),
            status=command.status.value,
            engine_version=command.engine_version,
            strategy_version=command.strategy_version,
        )
        return await self._record(
            command=command,
            row=row,
            idempotency_key=idempotency_key,
            resource_type=ResourceType.HEARTBEAT,
            resource_id=command.event_id,
            received_at=received_at,
        )

    async def ingest_bot_cycle(
        self,
        command: BotCycleRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        received_at = datetime.now(UTC)
        row = BotCycle(
            **_event_columns(command, received_at),
            cycle_id=command.cycle_id,
            status=command.status.value,
            timeframe=command.timeframe,
            instruments=_instruments_json(command.instruments),
            started_at=command.started_at,
            completed_at=command.completed_at,
            error=command.error,
        )
        return await self._record(
            command=command,
            row=row,
            idempotency_key=idempotency_key,
            resource_type=ResourceType.BOT_CYCLE,
            resource_id=command.cycle_id,
            received_at=received_at,
        )

    async def ingest_backtest_report(
        self,
        command: BacktestReportRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        received_at = datetime.now(UTC)
        metrics = command.metrics
        row = BacktestReport(
            **_event_columns(command, received_at),
            report_id=command.report_id,
            strategy_name=command.strategy_name,
            strategy_version=command.strategy_version,
            data_started_at=command.data_started_at,
            data_ended_at=command.data_ended_at,
            universe=_instruments_json(command.universe),
            parameters=command.parameters,
            total_return=metrics.total_return,
            max_drawdown=metrics.max_drawdown,
            sharpe_ratio=metrics.sharpe_ratio,
            sortino_ratio=metrics.sortino_ratio,
            trade_count=metrics.trade_count,
            win_rate=metrics.win_rate,
            profit_factor=metrics.profit_factor,
            extra_metrics=_decimal_map_json(command.extra_metrics),
        )
        return await self._record(
            command=command,
            row=row,
            idempotency_key=idempotency_key,
            resource_type=ResourceType.BACKTEST_REPORT,
            resource_id=command.report_id,
            received_at=received_at,
        )

    async def ingest_signal(
        self,
        command: SignalRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        received_at = datetime.now(UTC)
        row = Signal(
            **_event_columns(command, received_at),
            **_instrument_columns(command.instrument),
            signal_id=command.signal_id,
            cycle_id=command.cycle_id,
            strategy_name=command.strategy_name,
            strategy_version=command.strategy_version,
            action=command.action.value,
            confidence=command.confidence,
            reference_price=command.reference_price,
            timeframe=command.timeframe,
            valid_until=command.valid_until,
            rationale=command.rationale,
            evidence_ids=list(command.evidence_ids),
        )
        return await self._record(
            command=command,
            row=row,
            idempotency_key=idempotency_key,
            resource_type=ResourceType.SIGNAL,
            resource_id=command.signal_id,
            received_at=received_at,
        )

    async def ingest_order_event(
        self,
        command: OrderEventRequest,
        *,
        idempotency_key: UUID,
    ) -> IngestionReceipt:
        received_at = datetime.now(UTC)
        row = OrderEvent(
            **_event_columns(command, received_at),
            **_instrument_columns(command.instrument),
            order_id=command.order_id,
            cycle_id=command.cycle_id,
            signal_id=command.signal_id,
            broker=command.broker,
            client_order_id=command.client_order_id,
            broker_order_id=command.broker_order_id,
            side=command.side.value,
            order_type=command.order_type.value,
            status=command.status.value,
            requested_quantity=command.requested_quantity,
            filled_quantity=command.filled_quantity,
            limit_price=command.limit_price,
            stop_price=command.stop_price,
            average_fill_price=command.average_fill_price,
            fee=command.fee,
        )
        return await self._record(
            command=command,
            row=row,
            idempotency_key=idempotency_key,
            resource_type=ResourceType.ORDER_EVENT,
            # An order produces several events, so the event is the resource.
            resource_id=command.event_id,
            received_at=received_at,
        )

    async def _record(
        self,
        *,
        command: BaseModel,
        row: Base,
        idempotency_key: UUID,
        resource_type: ResourceType,
        resource_id: UUID,
        received_at: datetime,
    ) -> IngestionReceipt:
        fingerprint = request_fingerprint(command)
        async with self._session_factory() as session:
            existing = await session.get(IngestionKey, idempotency_key)
            if existing is not None:
                return _replay_receipt(existing, fingerprint)

            session.add(row)
            session.add(
                IngestionKey(
                    idempotency_key=idempotency_key,
                    resource_type=resource_type.value,
                    resource_id=resource_id,
                    request_fingerprint=fingerprint,
                    received_at=received_at,
                )
            )
            try:
                await session.commit()
            except IntegrityError as error:
                await session.rollback()
                # Either a concurrent request won the race for this key, or the
                # event itself was already stored under a different key.
                concurrent = await session.get(IngestionKey, idempotency_key)
                if concurrent is not None:
                    return _replay_receipt(concurrent, fingerprint)
                raise DuplicateEventError(
                    "the event was already recorded under a different "
                    "idempotency key"
                ) from error

            return IngestionReceipt(
                resource_id=resource_id,
                resource_type=resource_type,
                idempotency_key=idempotency_key,
                received_at=received_at,
            )
