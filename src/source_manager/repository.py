from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

from src.document_resolver import DEFAULT_REGISTRY_PATH, load_registry, validate_registry


class SourceManagerRepository:
    def __init__(self, registry_path: str | Path = DEFAULT_REGISTRY_PATH):
        self.path = Path(registry_path)

    def load(self) -> dict[str, Any]:
        data = load_registry(self.path)
        data.setdefault("source_manager", {}).setdefault("audit_log", [])
        data["source_manager"].setdefault("production_index", {"version": "legacy", "document_ids": []})
        data["source_manager"].setdefault("test_indexes", {})
        return data

    def save(self, registry: dict[str, Any]) -> None:
        validate_registry(registry)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            backup_dir = self.path.parent / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            shutil.copy2(self.path, backup_dir / f"{self.path.stem}.{stamp}.json")
        payload = json.dumps(registry, ensure_ascii=False, indent=2) + "\n"
        handle, temporary_name = tempfile.mkstemp(prefix=self.path.name + ".", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, self.path)
        finally:
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)

    def transaction(self, operation):
        current = self.load()
        candidate = deepcopy(current)
        result = operation(candidate)
        self.save(candidate)
        return result
