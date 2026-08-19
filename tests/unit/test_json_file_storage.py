from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest

from trading_backend.storage.json_file import JsonFileStorage


@dataclass(frozen=True)
class StoredOrder:
    id: UUID
    quantity: Decimal
    submitted_at: datetime


def test_json_file_storage_persists_jsonable_values(tmp_path: Path) -> None:
    storage = JsonFileStorage(tmp_path)
    order = StoredOrder(
        id=UUID("92ca9886-dc84-4ef9-8c68-b858a2549b21"),
        quantity=Decimal("0.10"),
        submitted_at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    asyncio.run(storage.save("orders/latest", order))

    saved = asyncio.run(storage.get("orders/latest"))
    assert saved == {
        "id": "92ca9886-dc84-4ef9-8c68-b858a2549b21",
        "quantity": "0.10",
        "submitted_at": "2026-01-01T00:00:00+00:00",
    }
    assert (tmp_path / "orders" / "latest.json").exists()


def test_json_file_storage_rejects_parent_path(tmp_path: Path) -> None:
    storage = JsonFileStorage(tmp_path)

    with pytest.raises(ValueError, match="invalid storage key"):
        asyncio.run(storage.save("../secret", "blocked"))


def test_json_file_storage_rejects_windows_parent_path(tmp_path: Path) -> None:
    storage = JsonFileStorage(tmp_path)

    with pytest.raises(ValueError, match="invalid storage key"):
        asyncio.run(storage.save("..\\secret", "blocked"))
