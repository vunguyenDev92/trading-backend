"""Relational schema for the version 1 ingestion contract.

Design rules:

* ``event_id`` is the primary key of every event table. Every ingestion event
  carries a globally unique ``event_id``, while ``cycle_id`` / ``order_id``
  repeat across status transitions of the same logical resource.
* Monetary and quantity fields are ``NUMERIC``, never floating point, so the
  ``Decimal`` precision guaranteed by the contract survives a round trip.
* Enum-valued fields are stored as short strings rather than native PostgreSQL
  enums, so extending the contract does not require a type migration.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Wide enough for crypto quantities and satoshi-level prices.
AMOUNT = Numeric(38, 18)
# Ratios and unbounded metrics such as total_return or sharpe_ratio.
RATIO = Numeric(28, 12)

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class IngestionEventMixin:
    """Columns shared by every ``IngestionEvent`` subclass in the contract."""

    event_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False)
    bot_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    run_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, index=True
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    # ``metadata`` is reserved by DeclarativeBase, so the attribute is renamed
    # while the column keeps the contract's name.
    event_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class InstrumentMixin:
    """A single flattened ``Instrument``, kept queryable by symbol."""

    asset_class: Mapped[str] = mapped_column(String(16), nullable=False)
    venue: Mapped[str] = mapped_column(String(128), nullable=False)
    symbol: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(128), nullable=False)


class Heartbeat(IngestionEventMixin, Base):
    __tablename__ = "heartbeats"

    status: Mapped[str] = mapped_column(String(16), nullable=False)
    engine_version: Mapped[str] = mapped_column(String(128), nullable=False)
    strategy_version: Mapped[str] = mapped_column(String(128), nullable=False)


class BotCycle(IngestionEventMixin, Base):
    __tablename__ = "bot_cycles"

    cycle_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(128), nullable=False)
    instruments: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class BacktestReport(IngestionEventMixin, Base):
    __tablename__ = "backtest_reports"

    report_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, index=True
    )
    strategy_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    strategy_version: Mapped[str] = mapped_column(String(128), nullable=False)
    data_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    data_ended_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    universe: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    total_return: Mapped[Decimal] = mapped_column(RATIO, nullable=False)
    max_drawdown: Mapped[Decimal] = mapped_column(RATIO, nullable=False)
    sharpe_ratio: Mapped[Decimal | None] = mapped_column(RATIO, nullable=True)
    sortino_ratio: Mapped[Decimal | None] = mapped_column(RATIO, nullable=True)
    trade_count: Mapped[int] = mapped_column(Integer, nullable=False)
    win_rate: Mapped[Decimal] = mapped_column(RATIO, nullable=False)
    profit_factor: Mapped[Decimal | None] = mapped_column(RATIO, nullable=True)
    extra_metrics: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )


class Signal(InstrumentMixin, IngestionEventMixin, Base):
    __tablename__ = "signals"

    signal_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, index=True
    )
    cycle_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, index=True
    )
    strategy_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    strategy_version: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(8), nullable=False)
    confidence: Mapped[Decimal] = mapped_column(RATIO, nullable=False)
    reference_price: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False)
    timeframe: Mapped[str] = mapped_column(String(128), nullable=False)
    valid_until: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)

    __table_args__ = (Index("ix_signals_bot_id_occurred_at", "bot_id", "occurred_at"),)


class OrderEvent(InstrumentMixin, IngestionEventMixin, Base):
    __tablename__ = "order_events"

    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, index=True
    )
    cycle_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, index=True
    )
    signal_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, index=True
    )
    broker: Mapped[str] = mapped_column(String(128), nullable=False)
    client_order_id: Mapped[str] = mapped_column(
        String(128), nullable=False, index=True
    )
    broker_order_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    order_type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    requested_quantity: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False)
    filled_quantity: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False)
    limit_price: Mapped[Decimal | None] = mapped_column(AMOUNT, nullable=True)
    stop_price: Mapped[Decimal | None] = mapped_column(AMOUNT, nullable=True)
    average_fill_price: Mapped[Decimal | None] = mapped_column(AMOUNT, nullable=True)
    fee: Mapped[Decimal | None] = mapped_column(AMOUNT, nullable=True)

    __table_args__ = (
        Index("ix_order_events_bot_id_occurred_at", "bot_id", "occurred_at"),
    )


class LearningObservation(Base):
    """One recorded M1/M5/M15/H1 feature snapshot for the ML pipeline.

    ``id`` is derived deterministically from ``symbol``, ``captured_at``,
    ``feature_schema_version`` and ``strategy_parameter_hash`` (see
    ``trading_backend.contracts.v1.learning.derive_observation_id``), so a
    retried write is naturally idempotent without a client-supplied key.
    """

    __tablename__ = "learning_observations"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False)
    bot_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    run_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, index=True
    )
    symbol: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    feature_schema_version: Mapped[str] = mapped_column(
        String(16), nullable=False, index=True
    )
    strategy_parameter_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    m1_features: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    m5_features: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    m15_features: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    h1_features: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    event_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        Index("ix_learning_observations_symbol_captured_at", "symbol", "captured_at"),
    )


class ForwardOutcomeLabel(Base):
    """The v1 triple-barrier outcome for one ``LearningObservation``.

    ``ambiguous`` marks the case where both barriers were touched within the
    same candle and the order of touch cannot be determined; such rows are
    excluded from training by the reader, not by this table.
    """

    __tablename__ = "forward_outcome_labels"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False)
    bot_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    run_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, index=True
    )
    observation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("learning_observations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    label_schema_version: Mapped[str] = mapped_column(
        String(16), nullable=False, index=True
    )
    horizon_candles: Mapped[int] = mapped_column(Integer, nullable=False)
    atr_value: Mapped[Decimal] = mapped_column(RATIO, nullable=False)
    upper_barrier: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False)
    lower_barrier: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False)
    outcome: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    ambiguous: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resolved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    event_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class IngestionKey(Base):
    """Idempotency ledger.

    ``request_fingerprint`` is the SHA-256 of the canonical JSON body. A repeat
    of the same key with a matching fingerprint replays the stored receipt; a
    mismatch is an ``idempotency_conflict``.
    """

    __tablename__ = "ingestion_keys"

    idempotency_key: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True
    )
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
