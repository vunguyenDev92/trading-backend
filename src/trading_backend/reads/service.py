from __future__ import annotations

from typing import Protocol

from trading_backend.storage.base import Storage
from trading_backend.storage.serialization import JsonValue, to_jsonable


class ReadModelService(Protocol):
    async def bot_status(self) -> JsonValue | None: ...

    async def latest_bot_cycle(self) -> JsonValue | None: ...

    async def latest_signal(self) -> JsonValue | None: ...

    async def latest_order_event(self) -> JsonValue | None: ...


class LegacyStorageReadModelService:
    """Reads the shared JSON-file/memory `Storage`, exactly as before.

    Used whenever ingestion is not Postgres-backed, so JSON-file and
    in-memory deployments keep their current read behavior unchanged.
    """

    def __init__(self, storage: Storage[object]) -> None:
        self._storage = storage

    async def bot_status(self) -> JsonValue | None:
        return await self._get("bot/status")

    async def latest_bot_cycle(self) -> JsonValue | None:
        return await self._get("bot/cycles/latest")

    async def latest_signal(self) -> JsonValue | None:
        return await self._get("signals/latest")

    async def latest_order_event(self) -> JsonValue | None:
        return await self._get("orders/latest")

    async def _get(self, key: str) -> JsonValue | None:
        value = await self._storage.get(key)
        if value is None:
            return None
        return to_jsonable(value)
