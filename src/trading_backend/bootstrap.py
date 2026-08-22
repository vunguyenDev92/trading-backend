from __future__ import annotations

from dataclasses import dataclass

from config.settings import AppSettings

from trading_backend.ingestion import IngestionService, UnavailableIngestionService
from trading_backend.storage.base import Storage
from trading_backend.storage.in_memory import InMemoryStorage
from trading_backend.storage.json_file import JsonFileStorage


@dataclass(frozen=True, slots=True)
class AppContainer:
    settings: AppSettings
    storage: Storage[object]
    ingestion: IngestionService


def build_container(
    settings: AppSettings,
    ingestion_service: IngestionService | None = None,
) -> AppContainer:
    if settings.providers.storage == "memory":
        storage: Storage[object] = InMemoryStorage[object]()
    elif settings.providers.storage == "json_file":
        storage = JsonFileStorage(settings.storage.path)
    else:
        raise NotImplementedError(
            f"storage provider is not available: {settings.providers.storage}"
        )
    return AppContainer(
        settings=settings,
        storage=storage,
        ingestion=ingestion_service or UnavailableIngestionService(),
    )
