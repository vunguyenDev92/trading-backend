"""Idempotency-ledger logic shared by every domain that writes through the
``ingestion_keys`` table (ingestion events, learning samples).

* unknown key                     -> insert, caller reports ``recorded``
* known key, same fingerprint     -> caller reports ``replayed``
* known key, different payload    -> ``IdempotencyConflictError``
* known resource, different key   -> ``DuplicateEventError``
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from trading_backend.db.models import Base, IngestionKey
from trading_backend.db.session import SessionFactory


class IdempotencyConflictError(RuntimeError):
    """The Idempotency-Key was replayed with a different request payload."""


class DuplicateEventError(RuntimeError):
    """The resource was already recorded under a different Idempotency-Key."""


def request_fingerprint(command: BaseModel) -> str:
    """SHA-256 over the canonical JSON body.

    Key ordering and separators are pinned so that a semantically identical
    retry always produces the same digest.
    """
    payload = command.model_dump(mode="json")
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class IdempotentWrite:
    status: Literal["recorded", "replayed"]
    resource_id: UUID
    idempotency_key: UUID
    received_at: datetime


def _replay(existing: IngestionKey, fingerprint: str) -> IdempotentWrite:
    if existing.request_fingerprint != fingerprint:
        raise IdempotencyConflictError(
            "the idempotency key was already used with a different payload"
        )
    return IdempotentWrite(
        status="replayed",
        resource_id=existing.resource_id,
        idempotency_key=existing.idempotency_key,
        received_at=existing.received_at,
    )


async def record_with_idempotency(
    session_factory: SessionFactory,
    *,
    command: BaseModel,
    row: Base,
    idempotency_key: UUID,
    resource_type: str,
    resource_id: UUID,
    received_at: datetime,
) -> IdempotentWrite:
    fingerprint = request_fingerprint(command)
    async with session_factory() as session:
        existing = await session.get(IngestionKey, idempotency_key)
        if existing is not None:
            return _replay(existing, fingerprint)

        session.add(row)
        session.add(
            IngestionKey(
                idempotency_key=idempotency_key,
                resource_type=resource_type,
                resource_id=resource_id,
                request_fingerprint=fingerprint,
                received_at=received_at,
            )
        )
        try:
            await session.commit()
        except IntegrityError as error:
            await session.rollback()
            # Either a concurrent request won the race for this key, or the
            # resource itself was already stored under a different key.
            concurrent = await session.get(IngestionKey, idempotency_key)
            if concurrent is not None:
                return _replay(concurrent, fingerprint)
            raise DuplicateEventError(
                "the event was already recorded under a different idempotency key"
            ) from error

        return IdempotentWrite(
            status="recorded",
            resource_id=resource_id,
            idempotency_key=idempotency_key,
            received_at=received_at,
        )
