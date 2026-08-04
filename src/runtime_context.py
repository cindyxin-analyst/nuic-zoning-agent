"""One application-level view of the active regulatory runtime."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from src.runtime_environment import runtime_project_root
from src.storage_backend import StorageConfig


@dataclass(frozen=True)
class RuntimeContext:
    storage_mode: str
    runtime_version: str | None
    registry_path: str
    active_index_path: str | None
    hydrated: bool
    manifest_valid: bool


def get_runtime_context() -> RuntimeContext:
    root = runtime_project_root()
    registry_path = root / "data" / "zoning_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    production = registry.get("source_manager", {}).get("production_index", {})
    index_value = production.get("path")
    index_path = root / str(index_value) if index_value else None
    storage_mode = StorageConfig.from_sources().mode
    if storage_mode == "local" and index_path is None:
        # The checked-in offline runtime predates source_manager metadata but
        # has one explicit canonical index. Cloud mode never takes this path.
        index_path = root / "storage" / "indexes" / "zoning_chunks.sqlite3"
    hydrated = bool(index_path and index_path.is_file() and index_path.stat().st_size > 0)
    return RuntimeContext(
        storage_mode=storage_mode,
        runtime_version=production.get("version") or ("bundled" if storage_mode == "local" else None),
        registry_path=str(registry_path),
        active_index_path=str(index_path) if index_path else None,
        hydrated=hydrated,
        manifest_valid=registry_path.is_file() and hydrated,
    )
