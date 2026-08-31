from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    model_validator,
)

BotId = Annotated[
    str,
    StringConstraints(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z0-9](?:[a-z0-9_-]{0,62}[a-z0-9])?$",
    ),
]
NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
ShortText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
]
PositiveDecimal = Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
NonNegativeDecimal = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]
Confidence = Annotated[Decimal, Field(ge=0, le=1, allow_inf_nan=False)]
Fraction = Annotated[Decimal, Field(ge=0, le=1, allow_inf_nan=False)]


class ContractModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class AssetClass(StrEnum):
    CRYPTO = "crypto"
    EQUITY = "equity"
    FOREX = "forex"
    FUTURES = "futures"
    OPTION = "option"


class HeartbeatStatus(StrEnum):
    STARTING = "starting"
    RUNNING = "running"
    DEGRADED = "degraded"
    STOPPING = "stopping"


class CycleStatus(StrEnum):
    """Terminal states a bot cycle can report.

    The four engine-specific values mirror `TradingBotRunner.BotCycleStatus`;
    a cycle that ends without an order is not a failure and must stay
    distinguishable from one that was rejected by risk or blocked by news.
    Stored as a string column, so extending this needs no migration.
    """

    STARTED = "started"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    NO_SIGNAL = "no_signal"
    NEWS_BLOCKED = "news_blocked"
    POSITION_OPEN = "position_open"
    ORDER_REJECTED = "order_rejected"


class SignalAction(StrEnum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


class OrderSide(StrEnum):
    BUY = "buy"
    SELL = "sell"


class OrderType(StrEnum):
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class OrderStatus(StrEnum):
    REQUESTED = "requested"
    SUBMITTED = "submitted"
    ACCEPTED = "accepted"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class ResourceType(StrEnum):
    HEARTBEAT = "heartbeat"
    BOT_CYCLE = "bot_cycle"
    BACKTEST_REPORT = "backtest_report"
    SIGNAL = "signal"
    ORDER_EVENT = "order_event"
    LEARNING_OBSERVATION = "learning_observation"
    FORWARD_OUTCOME_LABEL = "forward_outcome_label"


class Instrument(ContractModel):
    asset_class: AssetClass
    venue: ShortText
    symbol: ShortText
    currency: ShortText


class IngestionEvent(ContractModel):
    schema_version: Literal["1.0"]
    bot_id: BotId
    run_id: UUID
    event_id: UUID
    occurred_at: AwareDatetime
    metadata: dict[str, JsonValue] = Field(default_factory=dict)


class HeartbeatRequest(IngestionEvent):
    status: HeartbeatStatus
    engine_version: ShortText
    strategy_version: ShortText


class BotCycleRequest(IngestionEvent):
    cycle_id: UUID
    status: CycleStatus
    timeframe: ShortText
    instruments: list[Instrument] = Field(min_length=1)
    started_at: AwareDatetime
    completed_at: AwareDatetime | None = None
    error: NonEmptyText | None = None


class BacktestMetrics(ContractModel):
    total_return: Decimal = Field(allow_inf_nan=False)
    max_drawdown: Fraction
    sharpe_ratio: Decimal | None = Field(default=None, allow_inf_nan=False)
    sortino_ratio: Decimal | None = Field(default=None, allow_inf_nan=False)
    trade_count: int = Field(ge=0)
    win_rate: Fraction
    profit_factor: NonNegativeDecimal | None = None


class BacktestReportRequest(IngestionEvent):
    report_id: UUID
    strategy_name: ShortText
    strategy_version: ShortText
    data_started_at: AwareDatetime
    data_ended_at: AwareDatetime
    universe: list[Instrument] = Field(min_length=1)
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    metrics: BacktestMetrics
    extra_metrics: dict[str, Decimal] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_data_range(self) -> Self:
        if self.data_ended_at <= self.data_started_at:
            raise ValueError("data_ended_at must be after data_started_at")
        return self


class SignalRequest(IngestionEvent):
    signal_id: UUID
    cycle_id: UUID
    strategy_name: ShortText
    strategy_version: ShortText
    instrument: Instrument
    action: SignalAction
    confidence: Confidence
    reference_price: PositiveDecimal
    timeframe: ShortText
    valid_until: AwareDatetime
    rationale: NonEmptyText
    evidence_ids: list[ShortText] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_validity_window(self) -> Self:
        if self.valid_until <= self.occurred_at:
            raise ValueError("valid_until must be after occurred_at")
        return self


class OrderEventRequest(IngestionEvent):
    order_id: UUID
    cycle_id: UUID
    signal_id: UUID
    broker: ShortText
    client_order_id: ShortText
    broker_order_id: ShortText | None = None
    instrument: Instrument
    side: OrderSide
    order_type: OrderType
    status: OrderStatus
    requested_quantity: PositiveDecimal
    filled_quantity: NonNegativeDecimal
    limit_price: PositiveDecimal | None = None
    stop_price: PositiveDecimal | None = None
    average_fill_price: PositiveDecimal | None = None
    fee: NonNegativeDecimal | None = None

    @model_validator(mode="after")
    def validate_filled_quantity(self) -> Self:
        if self.filled_quantity > self.requested_quantity:
            raise ValueError("filled_quantity cannot exceed requested_quantity")
        return self


class IngestionReceipt(ContractModel):
    resource_id: UUID
    resource_type: ResourceType
    # "recorded" is returned with 201 for a first write; "replayed" is returned
    # with 200 when the same Idempotency-Key carried the same payload.
    status: Literal["recorded", "replayed"] = "recorded"
    idempotency_key: UUID
    received_at: AwareDatetime


ErrorCode = Literal[
    "validation_error",
    "unauthorized",
    "idempotency_conflict",
    "duplicate_event",
    "ingestion_unavailable",
    "observation_not_found",
]


class ErrorResponse(ContractModel):
    code: ErrorCode
    message: str
    details: list[dict[str, JsonValue]] | None = None
