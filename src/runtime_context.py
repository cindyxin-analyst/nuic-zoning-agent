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
    cloud_runtime_ready: bool = False
    analysis_fallback_ready: bool = False
    source_submission_ready: bool = False
    safe_error_reference: str | None = None
    property_analysis_ready: bool = False


def get_runtime_context() -> RuntimeContext:
    from src.runtime_environment import bootstrap_runtime_nonfatal
    status = bootstrap_runtime_nonfatal()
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
        hydrated=hydrated or status.analysis_fallback_ready,
        manifest_valid=registry_path.is_file() and hydrated,
        cloud_runtime_ready=status.cloud_runtime_ready,
        analysis_fallback_ready=status.analysis_fallback_ready,
        source_submission_ready=status.source_submission_ready,
        safe_error_reference=status.safe_error_reference,
        property_analysis_ready=status.property_analysis_ready,
    )
