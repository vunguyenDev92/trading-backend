from __future__ import annotations

import uvicorn
from fastapi import FastAPI, HTTPException

from config.logging import configure_logging
from config.settings import AppSettings, get_settings
from trading_backend.bootstrap import AppContainer, build_container
from trading_backend.storage.serialization import JsonValue, to_jsonable


def create_app(settings: AppSettings | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    configure_logging(app_settings.logging)
    container = build_container(app_settings)

    app = FastAPI(title=app_settings.app_name, version=app_settings.version)
    app.state.container = container

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": app_settings.app_name}

    @app.get("/ready", tags=["system"])
    async def ready() -> dict[str, str]:
        return {
            "status": "ready",
            "storage": container.storage.__class__.__name__,
        }

    @app.get("/bot/status", tags=["bot"], response_model=None)
    async def bot_status() -> JsonValue:
        return await _read_storage_value(container, "bot/status")

    @app.get("/bot/cycles/latest", tags=["bot"], response_model=None)
    async def latest_bot_cycle() -> JsonValue:
        return await _read_storage_value(container, "bot/cycles/latest")

    @app.get("/signals/latest", tags=["trading"], response_model=None)
    async def latest_signal() -> JsonValue:
        return await _read_storage_value(container, "signals/latest")

    @app.get("/orders/latest", tags=["trading"], response_model=None)
    async def latest_order() -> JsonValue:
        return await _read_storage_value(container, "orders/latest")

    return app


async def _read_storage_value(container: AppContainer, key: str) -> JsonValue:
    value = await container.storage.get(key)
    if value is None:
        raise HTTPException(status_code=404, detail=f"storage key not found: {key}")
    return to_jsonable(value)


app = create_app()


def run() -> None:
    settings = get_settings()
    uvicorn.run(
        "apps.api.main:app",
        host=settings.api.host,
        port=settings.api.port,
        reload=settings.app_env == "local",
    )
