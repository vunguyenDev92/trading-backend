from __future__ import annotations

from typing import cast

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import JsonValue

from trading_backend.contracts.v1.ingestion import ErrorCode, ErrorResponse
from trading_backend.ingestion import (
    DuplicateEventError,
    IdempotencyConflictError,
    IngestionUnavailableError,
)
from trading_backend.learning import InvalidCursorError, ObservationNotFoundError


class ApiError(Exception):
    def __init__(
        self,
        *,
        status_code: int,
        code: ErrorCode,
        message: str,
        details: list[dict[str, JsonValue]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error = ErrorResponse(code=code, message=message, details=details)


async def api_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    error = cast(ApiError, exc)
    return JSONResponse(
        status_code=error.status_code,
        content=error.error.model_dump(mode="json"),
    )


async def ingestion_unavailable_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    error = cast(IngestionUnavailableError, exc)
    response = ErrorResponse(
        code="ingestion_unavailable",
        message=str(error),
    )
    return JSONResponse(status_code=503, content=response.model_dump(mode="json"))


async def idempotency_conflict_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    error = cast(IdempotencyConflictError, exc)
    response = ErrorResponse(code="idempotency_conflict", message=str(error))
    return JSONResponse(status_code=409, content=response.model_dump(mode="json"))


async def duplicate_event_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    error = cast(DuplicateEventError, exc)
    response = ErrorResponse(code="duplicate_event", message=str(error))
    return JSONResponse(status_code=409, content=response.model_dump(mode="json"))


async def observation_not_found_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    error = cast(ObservationNotFoundError, exc)
    response = ErrorResponse(code="observation_not_found", message=str(error))
    return JSONResponse(status_code=404, content=response.model_dump(mode="json"))


async def invalid_cursor_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    error = cast(InvalidCursorError, exc)
    response = ErrorResponse(code="validation_error", message=str(error))
    return JSONResponse(status_code=422, content=response.model_dump(mode="json"))


async def validation_error_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    validation_error = cast(RequestValidationError, exc)
    details: list[dict[str, JsonValue]] = []
    for error in validation_error.errors():
        details.append(
            {
                "location": [str(part) for part in error["loc"]],
                "message": str(error["msg"]),
                "type": str(error["type"]),
            }
        )
    response = ErrorResponse(
        code="validation_error",
        message="request validation failed",
        details=details,
    )
    return JSONResponse(status_code=422, content=response.model_dump(mode="json"))
