from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response

from apps.api.routes.deps import BearerToken, container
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

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {
        "model": IngestionReceipt,
        "description": (
            "A replay of a previously recorded idempotent request. The receipt "
            "carries status=replayed and repeats the original resource_id."
        ),
    },
    401: {"model": ErrorResponse, "description": "Bearer token is missing or invalid."},
    409: {
        "model": ErrorResponse,
        "description": (
            "idempotency_conflict: the key was reused with a different payload. "
            "duplicate_event: the event_id was already stored under another key."
        ),
    },
    422: {"model": ErrorResponse, "description": "Request validation failed."},
    503: {
        "model": ErrorResponse,
        "description": "Ingestion persistence is not configured or available.",
    },
}

IdempotencyKey = Annotated[UUID, Header(alias="Idempotency-Key")]


def get_ingestion_service(request: Request) -> IngestionService:
    return container(request).ingestion


def _with_replay_status(
    response: Response,
    receipt: IngestionReceipt,
) -> IngestionReceipt:
    # A first write answers 201; an idempotent replay answers 200 so a retrying
    # client can tell that nothing new was created.
    if receipt.status == "replayed":
        response.status_code = 200
    return receipt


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
    response: Response,
) -> IngestionReceipt:
    receipt = await service.ingest_heartbeat(
        command,
        idempotency_key=idempotency_key,
    )
    return _with_replay_status(response, receipt)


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
    response: Response,
) -> IngestionReceipt:
    receipt = await service.ingest_bot_cycle(
        command,
        idempotency_key=idempotency_key,
    )
    return _with_replay_status(response, receipt)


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
    response: Response,
) -> IngestionReceipt:
    receipt = await service.ingest_backtest_report(
        command,
        idempotency_key=idempotency_key,
    )
    return _with_replay_status(response, receipt)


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
    response: Response,
) -> IngestionReceipt:
    receipt = await service.ingest_signal(
        command,
        idempotency_key=idempotency_key,
    )
    return _with_replay_status(response, receipt)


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
    response: Response,
) -> IngestionReceipt:
    receipt = await service.ingest_order_event(
        command,
        idempotency_key=idempotency_key,
    )
    return _with_replay_status(response, receipt)
