from __future__ import annotations

from copy import deepcopy

import pytest
from pydantic import ValidationError

from trading_backend.contracts.v1 import BotCycleRequest, SignalRequest
from trading_backend.contracts.v1.ingestion import CycleStatus


def signal_payload() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "bot_id": "paper-bot-01",
        "run_id": "10000000-0000-4000-8000-000000000001",
        "event_id": "10000000-0000-4000-8000-000000000002",
        "occurred_at": "2026-08-20T10:00:00Z",
        "metadata": {"source": "strategy-cycle"},
        "signal_id": "10000000-0000-4000-8000-000000000003",
        "cycle_id": "10000000-0000-4000-8000-000000000004",
        "strategy_name": "trend-volatility",
        "strategy_version": "1.0.0",
        "instrument": {
            "asset_class": "crypto",
            "venue": "binance",
            "symbol": "BTCUSDT",
            "currency": "USDT",
        },
        "action": "hold",
        "confidence": "0.75",
        "reference_price": "113456.78",
        "timeframe": "1h",
        "valid_until": "2026-08-20T11:00:00Z",
        "rationale": "Trend and volatility filters disagree.",
        "evidence_ids": ["candle:2026-08-20T10:00:00Z"],
    }


def test_signal_contract_accepts_hold_and_serializes_decimals_as_strings() -> None:
    signal = SignalRequest.model_validate(signal_payload())

    encoded = signal.model_dump(mode="json")

    assert encoded["action"] == "hold"
    assert encoded["confidence"] == "0.75"
    assert encoded["reference_price"] == "113456.78"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("run_id", "not-a-uuid"),
        ("occurred_at", "2026-08-20T10:00:00"),
        ("action", "wait"),
        ("confidence", "1.01"),
        ("reference_price", "not-a-decimal"),
    ],
)
def test_signal_contract_rejects_invalid_core_fields(
    field: str,
    value: object,
) -> None:
    payload = deepcopy(signal_payload())
    payload[field] = value

    with pytest.raises(ValidationError):
        SignalRequest.model_validate(payload)


def test_signal_contract_rejects_unknown_fields() -> None:
    payload = signal_payload()
    payload["unexpected"] = True

    with pytest.raises(ValidationError):
        SignalRequest.model_validate(payload)


def bot_cycle_payload(status: str) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "bot_id": "trading-engine-bot",
        "run_id": "10000000-0000-4000-8000-000000000001",
        "event_id": "10000000-0000-4000-8000-000000000005",
        "occurred_at": "2026-08-20T10:00:00Z",
        "metadata": {"candle_count": 0},
        "cycle_id": "10000000-0000-4000-8000-000000000004",
        "status": status,
        "timeframe": "M1",
        "instruments": [
            {
                "asset_class": "forex",
                "venue": "mt5-demo",
                "symbol": "EURUSD",
                "currency": "USD",
            }
        ],
        "started_at": "2026-08-20T09:59:00Z",
        "completed_at": "2026-08-20T10:00:00Z",
        "error": None,
    }


@pytest.mark.parametrize(
    "status",
    [
        "completed",
        "failed",
        # The engine reports these four; before they were widened into
        # CycleStatus every one of them was rejected with a 422.
        "no_signal",
        "news_blocked",
        "position_open",
        "order_rejected",
    ],
)
def test_bot_cycle_contract_accepts_every_engine_status(status: str) -> None:
    command = BotCycleRequest.model_validate(bot_cycle_payload(status))

    assert command.status == CycleStatus(status)


def test_bot_cycle_contract_still_rejects_an_unknown_status() -> None:
    with pytest.raises(ValidationError):
        BotCycleRequest.model_validate(bot_cycle_payload("teleported"))
