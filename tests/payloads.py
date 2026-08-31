"""Valid v1 ingestion request bodies, shared by unit and integration tests.

Kept in one place so a contract change breaks every test that depends on it at
once instead of drifting between suites.
"""

from __future__ import annotations

HEARTBEAT_EVENT_ID = "10000000-0000-4000-8000-000000000010"
BOT_CYCLE_EVENT_ID = "10000000-0000-4000-8000-000000000020"
CYCLE_ID = "10000000-0000-4000-8000-000000000021"
BACKTEST_EVENT_ID = "10000000-0000-4000-8000-000000000030"
REPORT_ID = "10000000-0000-4000-8000-000000000031"
SIGNAL_EVENT_ID = "10000000-0000-4000-8000-000000000040"
SIGNAL_ID = "10000000-0000-4000-8000-000000000041"
ORDER_EVENT_ID = "10000000-0000-4000-8000-000000000050"
ORDER_ID = "10000000-0000-4000-8000-000000000051"
RUN_ID = "10000000-0000-4000-8000-000000000001"


def common_event(event_id: str) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "bot_id": "paper-bot-01",
        "run_id": RUN_ID,
        "event_id": event_id,
        "occurred_at": "2026-08-20T10:00:00Z",
        "metadata": {"environment": "paper"},
    }


def instrument() -> dict[str, object]:
    return {
        "asset_class": "crypto",
        "venue": "binance",
        "symbol": "BTCUSDT",
        "currency": "USDT",
    }


def heartbeat_payload(event_id: str = HEARTBEAT_EVENT_ID) -> dict[str, object]:
    return {
        **common_event(event_id),
        "status": "running",
        "engine_version": "0.1.0",
        "strategy_version": "1.0.0",
    }


def bot_cycle_payload(event_id: str = BOT_CYCLE_EVENT_ID) -> dict[str, object]:
    return {
        **common_event(event_id),
        "cycle_id": CYCLE_ID,
        "status": "completed",
        "timeframe": "1h",
        "instruments": [instrument()],
        "started_at": "2026-08-20T09:59:00Z",
        "completed_at": "2026-08-20T10:00:00Z",
        "error": None,
    }


def backtest_report_payload(event_id: str = BACKTEST_EVENT_ID) -> dict[str, object]:
    return {
        **common_event(event_id),
        "report_id": REPORT_ID,
        "strategy_name": "trend-volatility",
        "strategy_version": "1.0.0",
        "data_started_at": "2025-01-01T00:00:00Z",
        "data_ended_at": "2026-01-01T00:00:00Z",
        "universe": [instrument()],
        "parameters": {"lookback": 20},
        "metrics": {
            "total_return": "0.12",
            "max_drawdown": "0.08",
            "sharpe_ratio": "1.2",
            "sortino_ratio": "1.5",
            "trade_count": 42,
            "win_rate": "0.55",
            "profit_factor": "1.3",
        },
        "extra_metrics": {"turnover": "2.5"},
    }


def signal_payload(event_id: str = SIGNAL_EVENT_ID) -> dict[str, object]:
    return {
        **common_event(event_id),
        "signal_id": SIGNAL_ID,
        "cycle_id": CYCLE_ID,
        "strategy_name": "trend-volatility",
        "strategy_version": "1.0.0",
        "instrument": instrument(),
        "action": "hold",
        "confidence": "0.75",
        "reference_price": "113456.78",
        "timeframe": "1h",
        "valid_until": "2026-08-20T11:00:00Z",
        "rationale": "Trend and volatility filters disagree.",
        "evidence_ids": ["candle:2026-08-20T10:00:00Z"],
    }


def learning_observation_payload(
    *,
    symbol: str = "BTCUSDT",
    captured_at: str = "2026-08-20T10:00:00Z",
    feature_schema_version: str = "1.0",
    strategy_parameter_hash: str = "hash-abc123",
) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "bot_id": "paper-bot-01",
        "run_id": RUN_ID,
        "symbol": symbol,
        "captured_at": captured_at,
        "feature_schema_version": feature_schema_version,
        "strategy_parameter_hash": strategy_parameter_hash,
        "m1_features": {"return_1": "0.0012", "range_pct": "0.0034"},
        "m5_features": {"return_1": "0.0056", "range_pct": "0.0078"},
        "m15_features": {"return_1": "0.0090", "range_pct": "0.0102"},
        "h1_features": {"return_1": "0.0123", "range_pct": "0.0145"},
        "metadata": {"environment": "paper"},
    }


def forward_outcome_label_payload(
    *,
    observation_id: str,
    outcome: str = "buy",
    ambiguous: bool = False,
    label_schema_version: str = "1.0",
    horizon_candles: int = 60,
) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "bot_id": "paper-bot-01",
        "run_id": RUN_ID,
        "observation_id": observation_id,
        "label_schema_version": label_schema_version,
        "horizon_candles": horizon_candles,
        "atr_value": "0.0015",
        "upper_barrier": "113600.00",
        "lower_barrier": "113300.00",
        "outcome": outcome,
        "ambiguous": ambiguous,
        "resolved_at": "2026-08-20T11:00:00Z",
        "metadata": {},
    }


def order_event_payload(event_id: str = ORDER_EVENT_ID) -> dict[str, object]:
    return {
        **common_event(event_id),
        "order_id": ORDER_ID,
        "cycle_id": CYCLE_ID,
        "signal_id": SIGNAL_ID,
        "broker": "binance-paper",
        "client_order_id": "paper-order-0001",
        "broker_order_id": None,
        "instrument": instrument(),
        "side": "buy",
        "order_type": "market",
        "status": "requested",
        "requested_quantity": "0.01",
        "filled_quantity": "0",
        "limit_price": None,
        "stop_price": None,
        "average_fill_price": None,
        "fee": None,
    }
