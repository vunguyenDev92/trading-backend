from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

T = TypeVar("T")


class Storage(ABC, Generic[T]):
    @abstractmethod
    async def save(self, key: str, value: T) -> None:
        raise NotImplementedError

    @abstractmethod
    async def get(self, key: str) -> T | None:
        raise NotImplementedError
