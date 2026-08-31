from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager

import uvicorn
from config.logging import configure_logging
from config.settings import AppSettings, get_settings
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from apps.api.errors import (
    ApiError,
    api_error_handler,
    duplicate_event_handler,
    idempotency_conflict_handler,
    ingestion_unavailable_handler,
    invalid_cursor_handler,
    observation_not_found_handler,
    validation_error_handler,
)
from apps.api.routes.ingestion import router as ingestion_router
from apps.api.routes.learning import router as learning_router
from trading_backend.bootstrap import build_container
from trading_backend.ingestion import (
    DuplicateEventError,
    IdempotencyConflictError,
    IngestionService,
    IngestionUnavailableError,
)
from trading_backend.learning import (
    InvalidCursorError,
    LearningService,
    ObservationNotFoundError,
)
from trading_backend.storage.serialization import JsonValue


def create_app(
    settings: AppSettings | None = None,
    ingestion_service: IngestionService | None = None,
    learning_service: LearningService | None = None,
) -> FastAPI:
    app_settings = settings or get_settings()
    configure_logging(app_settings.logging)
    container = build_container(app_settings, ingestion_service, learning_service)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if container.engine is not None:
                await container.engine.dispose()

    app = FastAPI(
        title=app_settings.app_name,
        version=app_settings.version,
        lifespan=lifespan,
    )
    app.state.container = container
    app.add_exception_handler(ApiError, api_error_handler)
    app.add_exception_handler(
        IngestionUnavailableError,
        ingestion_unavailable_handler,
    )
    app.add_exception_handler(
        IdempotencyConflictError,
        idempotency_conflict_handler,
    )
    app.add_exception_handler(DuplicateEventError, duplicate_event_handler)
    app.add_exception_handler(ObservationNotFoundError, observation_not_found_handler)
    app.add_exception_handler(InvalidCursorError, invalid_cursor_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.include_router(ingestion_router)
    app.include_router(learning_router)

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": app_settings.app_name}

    @app.get("/ready", tags=["system"], response_model=None)
    async def ready() -> dict[str, str] | JSONResponse:
        body = {"status": "ready", "storage": container.storage.__class__.__name__}
        if container.engine is None:
            return body
        try:
            async with container.engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except Exception:
            return JSONResponse(
                status_code=503,
                content={**body, "status": "not_ready", "database": "unreachable"},
            )
        return {**body, "database": "ok"}

    @app.get("/bot/status", tags=["bot"], response_model=None)
    async def bot_status() -> JsonValue:
        return await _or_404(container.read_model.bot_status(), "bot/status")

    @app.get("/bot/cycles/latest", tags=["bot"], response_model=None)
    async def latest_bot_cycle() -> JsonValue:
        return await _or_404(
            container.read_model.latest_bot_cycle(), "bot/cycles/latest"
        )

    @app.get("/signals/latest", tags=["trading"], response_model=None)
    async def latest_signal() -> JsonValue:
        return await _or_404(container.read_model.latest_signal(), "signals/latest")

    @app.get("/orders/latest", tags=["trading"], response_model=None)
    async def latest_order() -> JsonValue:
        return await _or_404(container.read_model.latest_order_event(), "orders/latest")

    return app


async def _or_404(value: Awaitable[JsonValue | None], key: str) -> JsonValue:
    result = await value
    if result is None:
        raise HTTPException(status_code=404, detail=f"storage key not found: {key}")
    return result


app = create_app()


def run() -> None:
    settings = get_settings()
    uvicorn.run(
        "apps.api.main:app",
        host=settings.api.host,
        port=settings.api.port,
        reload=settings.app_env == "local",
    )
