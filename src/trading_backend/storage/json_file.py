from __future__ import annotations

import json
from pathlib import Path

from trading_backend.storage.base import Storage
from trading_backend.storage.serialization import to_jsonable


class JsonFileStorage(Storage[object]):
    def __init__(self, root_path: str | Path) -> None:
        self._root_path = Path(root_path).resolve()

    async def save(self, key: str, value: object) -> None:
        path = self._path_for_key(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_name(f"{path.name}.tmp")
        tmp_path.write_text(
            json.dumps(to_jsonable(value), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        tmp_path.replace(path)

    async def get(self, key: str) -> object | None:
        path = self._path_for_key(key)
        if not path.exists():
            return None
        decoded: object = json.loads(path.read_text(encoding="utf-8"))
        return decoded

    def _path_for_key(self, key: str) -> Path:
        parts = key.split("/")
        if (
            not key
            or key.startswith("/")
            or "\\" in key
            or any(not part or part in {".", ".."} for part in parts)
        ):
            raise ValueError(f"invalid storage key: {key}")
        path = self._root_path.joinpath(*parts).with_suffix(".json").resolve()
        if not path.is_relative_to(self._root_path):
            raise ValueError(f"invalid storage key: {key}")
        return path
