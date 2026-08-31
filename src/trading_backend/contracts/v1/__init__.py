"""Version 1 public ingestion contracts."""

from trading_backend.contracts.v1.ingestion import (
    BacktestReportRequest,
    BotCycleRequest,
    ErrorResponse,
    HeartbeatRequest,
    IngestionReceipt,
    OrderEventRequest,
    SignalRequest,
)
from trading_backend.contracts.v1.learning import (
    BatchItemOutcome,
    BatchItemResult,
    ForwardOutcomeLabelBatchRequest,
    ForwardOutcomeLabelBatchResponse,
    ForwardOutcomeLabelRequest,
    LabelOutcome,
    LearningObservationBatchRequest,
    LearningObservationBatchResponse,
    LearningObservationRequest,
    LearningReceipt,
    LearningSample,
    LearningSamplesPage,
)

__all__ = [
    "BacktestReportRequest",
    "BatchItemOutcome",
    "BatchItemResult",
    "BotCycleRequest",
    "ErrorResponse",
    "ForwardOutcomeLabelBatchRequest",
    "ForwardOutcomeLabelBatchResponse",
    "ForwardOutcomeLabelRequest",
    "HeartbeatRequest",
    "IngestionReceipt",
    "LabelOutcome",
    "LearningObservationBatchRequest",
    "LearningObservationBatchResponse",
    "LearningObservationRequest",
    "LearningReceipt",
    "LearningSample",
    "LearningSamplesPage",
    "OrderEventRequest",
    "SignalRequest",
]
