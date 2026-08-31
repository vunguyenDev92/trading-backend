from __future__ import annotations

from dataclasses import dataclass

from config.settings import AppSettings
from sqlalchemy.ext.asyncio import AsyncEngine

from trading_backend.db.session import create_database_engine, create_session_factory
from trading_backend.ingestion import IngestionService, UnavailableIngestionService
from trading_backend.ingestion.postgres import PostgresIngestionService
from trading_backend.learning import LearningService, UnavailableLearningService
from trading_backend.learning.postgres import PostgresLearningService
from trading_backend.reads import LegacyStorageReadModelService, ReadModelService
from trading_backend.reads.postgres import PostgresReadModelService
from trading_backend.storage.base import Storage
from trading_backend.storage.in_memory import InMemoryStorage
from trading_backend.storage.json_file import JsonFileStorage


@dataclass(frozen=True, slots=True)
class AppContainer:
    settings: AppSettings
    storage: Storage[object]
    ingestion: IngestionService
    learning: LearningService
    read_model: ReadModelService
    # Present only when ingestion is backed by PostgreSQL; the API disposes of
    # it on shutdown.
    engine: AsyncEngine | None = None


def _build_storage(settings: AppSettings) -> Storage[object]:
    if settings.providers.storage == "memory":
        return InMemoryStorage[object]()
    if settings.providers.storage == "json_file":
        return JsonFileStorage(settings.storage.path)
    raise NotImplementedError(
        f"storage provider is not available: {settings.providers.storage}"
    )


def build_container(
    settings: AppSettings,
    ingestion_service: IngestionService | None = None,
    learning_service: LearningService | None = None,
) -> AppContainer:
    storage = _build_storage(settings)

    # An injected service always wins, which is what keeps the API testable
    # without a database.
    if ingestion_service is not None or learning_service is not None:
        return AppContainer(
            settings=settings,
            storage=storage,
            ingestion=ingestion_service or UnavailableIngestionService(),
            learning=learning_service or UnavailableLearningService(),
            read_model=LegacyStorageReadModelService(storage),
        )

    if settings.providers.ingestion == "postgres":
        engine = create_database_engine(settings.database)
        session_factory = create_session_factory(engine)
        return AppContainer(
            settings=settings,
            storage=storage,
            ingestion=PostgresIngestionService(session_factory),
            learning=PostgresLearningService(session_factory),
            read_model=PostgresReadModelService(session_factory),
            engine=engine,
        )

    return AppContainer(
        settings=settings,
        storage=storage,
        ingestion=UnavailableIngestionService(),
        learning=UnavailableLearningService(),
        read_model=LegacyStorageReadModelService(storage),
    )
