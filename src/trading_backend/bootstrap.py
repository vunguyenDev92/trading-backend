from __future__ import annotations

from dataclasses import dataclass

from config.settings import AppSettings

from trading_backend.storage.base import Storage
from trading_backend.storage.in_memory import InMemoryStorage
from trading_backend.storage.json_file import JsonFileStorage


@dataclass(frozen=True, slots=True)
class AppContainer:
    settings: AppSettings
    storage: Storage[object]


def build_container(settings: AppSettings) -> AppContainer:
    if settings.providers.storage == "memory":
        storage: Storage[object] = InMemoryStorage[object]()
    elif settings.providers.storage == "json_file":
        storage = JsonFileStorage(settings.storage.path)
    else:
        raise NotImplementedError(
            f"storage provider is not available: {settings.providers.storage}"
        )
    return AppContainer(settings=settings, storage=storage)
