"""Postgres-backed read models for the legacy `/bot/*` and `/*/latest` APIs.

Each method returns the single most recent row (by `occurred_at`) across every
bot, mirroring the "one global latest value" semantics the legacy JSON-file
`Storage` had. There is no dedicated "bot status" table, so `bot_status` is
derived from the latest `Heartbeat` row instead.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import inspect, select

from trading_backend.db.models import Base, BotCycle, Heartbeat, OrderEvent, Signal
from trading_backend.db.session import SessionFactory
from trading_backend.storage.serialization import JsonValue, to_jsonable


def _row_to_dict(row: Base) -> dict[str, Any]:
    mapper = inspect(row).mapper
    return {attr.key: getattr(row, attr.key) for attr in mapper.column_attrs}


class PostgresReadModelService:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    async def bot_status(self) -> JsonValue | None:
        heartbeat = await self._latest(Heartbeat)
        if heartbeat is None:
            return None
        return to_jsonable(
            {
                "status": heartbeat.status,
                "bot_id": heartbeat.bot_id,
                "occurred_at": heartbeat.occurred_at,
                "engine_version": heartbeat.engine_version,
                "strategy_version": heartbeat.strategy_version,
            }
        )

    async def latest_bot_cycle(self) -> JsonValue | None:
        row = await self._latest(BotCycle)
        return None if row is None else to_jsonable(_row_to_dict(row))

    async def latest_signal(self) -> JsonValue | None:
        row = await self._latest(Signal)
        return None if row is None else to_jsonable(_row_to_dict(row))

    async def latest_order_event(self) -> JsonValue | None:
        row = await self._latest(OrderEvent)
        return None if row is None else to_jsonable(_row_to_dict(row))

    async def _latest(self, model: type[Any]) -> Any | None:
        async with self._session_factory() as session:
            result = await session.execute(
                select(model).order_by(model.occurred_at.desc()).limit(1)
            )
            return result.scalar_one_or_none()
