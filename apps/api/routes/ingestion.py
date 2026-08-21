from __future__ import annotations

from typing import Annotated, Any, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from apps.api.errors import ApiError
from trading_backend.bootstrap import AppContainer
from trading_backend.contracts.v1 import (
    BacktestReportRequest,
    BotCycleRequest,
    ErrorResponse,
    HeartbeatRequest,
    IngestionReceipt,
    OrderEventRequest,
    SignalRequest,
)
from trading_backend.ingestion import IngestionService

router = APIRouter(prefix="/v1", tags=["ingestion"])
bearer_scheme = HTTPBearer(auto_error=False)

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {
        "model": IngestionReceipt,
        "description": "A replay of a previously recorded idempotent request.",
    },
    401: {"model": ErrorResponse, "description": "Bearer token is missing."},
    409: {
        "model": ErrorResponse,
        "description": "The idempotency key was used with a different payload.",
    },
    422: {"model": ErrorResponse, "description": "Request validation failed."},
    503: {
        "model": ErrorResponse,
        "description": "Ingestion persistence is not configured or available.",
    },
}

IdempotencyKey = Annotated[UUID, Header(alias="Idempotency-Key")]


async def require_bearer_token(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Security(bearer_scheme),
    ],
) -> str:
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise ApiError(
            status_code=401,
            code="unauthorized",
            message="a bearer token is required",
        )
    return credentials.credentials


def get_ingestion_service(request: Request) -> IngestionService:
    container = cast(AppContainer, request.app.state.container)
    return container.ingestion


BearerToken = Annotated[str, Depends(require_bearer_token)]
IngestionServiceDependency = Annotated[
    IngestionService,
    Depends(get_ingestion_service),
]


@router.post(
    "/heartbeats",
    response_model=IngestionReceipt,
    status_code=201,
    responses=ERROR_RESPONSES,
)
async def ingest_heartbeat(
    command: HeartbeatRequest,
    idempotency_key: IdempotencyKey,
    _token: BearerToken,
    service: IngestionServiceDependency,
) -> IngestionReceipt:
    return await service.ingest_heartbeat(
        command,
        idempotency_key=idempotency_key,
    )


@router.post(
    "/bot-cycles",
    response_model=IngestionReceipt,
    status_code=201,
    responses=ERROR_RESPONSES,
)
async def ingest_bot_cycle(
    command: BotCycleRequest,
    idempotency_key: IdempotencyKey,
    _token: BearerToken,
    service: IngestionServiceDependency,
) -> IngestionReceipt:
    return await service.ingest_bot_cycle(
        command,
        idempotency_key=idempotency_key,
    )


@router.post(
    "/backtest-reports",
    response_model=IngestionReceipt,
    status_code=201,
    responses=ERROR_RESPONSES,
)
async def ingest_backtest_report(
    command: BacktestReportRequest,
    idempotency_key: IdempotencyKey,
    _token: BearerToken,
    service: IngestionServiceDependency,
) -> IngestionReceipt:
    return await service.ingest_backtest_report(
        command,
        idempotency_key=idempotency_key,
    )


@router.post(
    "/signals",
    response_model=IngestionReceipt,
    status_code=201,
    responses=ERROR_RESPONSES,
)
async def ingest_signal(
    command: SignalRequest,
    idempotency_key: IdempotencyKey,
    _token: BearerToken,
    service: IngestionServiceDependency,
) -> IngestionReceipt:
    return await service.ingest_signal(
        command,
        idempotency_key=idempotency_key,
    )


@router.post(
    "/order-events",
    response_model=IngestionReceipt,
    status_code=201,
    responses=ERROR_RESPONSES,
)
async def ingest_order_event(
    command: OrderEventRequest,
    idempotency_key: IdempotencyKey,
    _token: BearerToken,
    service: IngestionServiceDependency,
) -> IngestionReceipt:
    return await service.ingest_order_event(
        command,
        idempotency_key=idempotency_key,
    )
