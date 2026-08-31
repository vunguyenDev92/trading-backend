from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response

from apps.api.routes.deps import BearerToken, container
from trading_backend.contracts.v1 import (
    ErrorResponse,
    ForwardOutcomeLabelBatchRequest,
    ForwardOutcomeLabelBatchResponse,
    ForwardOutcomeLabelRequest,
    LearningObservationBatchRequest,
    LearningObservationBatchResponse,
    LearningObservationRequest,
    LearningReceipt,
    LearningSamplesPage,
)
from trading_backend.learning import LearningService

router = APIRouter(prefix="/v1", tags=["learning"])

DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 1000

WRITE_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {
        "model": LearningReceipt,
        "description": "A replay of a previously recorded, identical request.",
    },
    401: {"model": ErrorResponse, "description": "Bearer token is missing or invalid."},
    404: {
        "model": ErrorResponse,
        "description": "observation_not_found: the label's observation_id is unknown.",
    },
    409: {
        "model": ErrorResponse,
        "description": (
            "idempotency_conflict: the derived id was reused with a different "
            "payload. duplicate_event: the resource was already recorded under "
            "a different derivation input."
        ),
    },
    422: {"model": ErrorResponse, "description": "Request validation failed."},
    503: {
        "model": ErrorResponse,
        "description": "Learning persistence is not configured or available.",
    },
}


def get_learning_service(request: Request) -> LearningService:
    return container(request).learning


LearningServiceDependency = Annotated[LearningService, Depends(get_learning_service)]


def _with_replay_status(
    response: Response, receipt: LearningReceipt
) -> LearningReceipt:
    if receipt.status == "replayed":
        response.status_code = 200
    return receipt


@router.post(
    "/learning-observations",
    response_model=LearningReceipt,
    status_code=201,
    responses=WRITE_ERROR_RESPONSES,
)
async def ingest_learning_observation(
    command: LearningObservationRequest,
    _token: BearerToken,
    service: LearningServiceDependency,
    response: Response,
) -> LearningReceipt:
    receipt = await service.ingest_observation(command)
    return _with_replay_status(response, receipt)


@router.post(
    "/learning-observations/batch",
    response_model=LearningObservationBatchResponse,
    status_code=200,
    responses=WRITE_ERROR_RESPONSES,
)
async def ingest_learning_observations_batch(
    command: LearningObservationBatchRequest,
    _token: BearerToken,
    service: LearningServiceDependency,
) -> LearningObservationBatchResponse:
    return await service.ingest_observations_batch(command)


@router.post(
    "/forward-outcome-labels",
    response_model=LearningReceipt,
    status_code=201,
    responses=WRITE_ERROR_RESPONSES,
)
async def ingest_forward_outcome_label(
    command: ForwardOutcomeLabelRequest,
    _token: BearerToken,
    service: LearningServiceDependency,
    response: Response,
) -> LearningReceipt:
    receipt = await service.ingest_label(command)
    return _with_replay_status(response, receipt)


@router.post(
    "/forward-outcome-labels/batch",
    response_model=ForwardOutcomeLabelBatchResponse,
    status_code=200,
    responses=WRITE_ERROR_RESPONSES,
)
async def ingest_forward_outcome_labels_batch(
    command: ForwardOutcomeLabelBatchRequest,
    _token: BearerToken,
    service: LearningServiceDependency,
) -> ForwardOutcomeLabelBatchResponse:
    return await service.ingest_labels_batch(command)


@router.get(
    "/learning-samples",
    response_model=LearningSamplesPage,
    status_code=200,
    responses={
        401: WRITE_ERROR_RESPONSES[401],
        422: WRITE_ERROR_RESPONSES[422],
        503: WRITE_ERROR_RESPONSES[503],
    },
)
async def list_learning_samples(
    _token: BearerToken,
    service: LearningServiceDependency,
    symbol: str | None = None,
    captured_from: datetime | None = None,
    captured_to: datetime | None = None,
    feature_schema_version: str | None = None,
    label_schema_version: str | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> LearningSamplesPage:
    return await service.list_samples(
        symbol=symbol,
        captured_from=captured_from,
        captured_to=captured_to,
        feature_schema_version=feature_schema_version,
        label_schema_version=label_schema_version,
        cursor=cursor,
        limit=limit,
    )
