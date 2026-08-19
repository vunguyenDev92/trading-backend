from __future__ import annotations

from trading_backend.storage.base import Storage, T


class InMemoryStorage(Storage[T]):
    def __init__(self) -> None:
        self._values: dict[str, T] = {}

    async def save(self, key: str, value: T) -> None:
        self._values[key] = value

    async def get(self, key: str) -> T | None:
        return self._values.get(key)
