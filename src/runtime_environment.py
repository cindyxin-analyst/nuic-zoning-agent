"""Resolve the durable project-shaped runtime used by query code."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path

from src.storage_backend import StorageBackendError, StorageConfig, create_storage_backend


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def runtime_project_root() -> Path:
    config = StorageConfig.from_sources()
    if config.mode == "local":
        root = config.local_data_dir
        return (PROJECT_ROOT / root).resolve() if not root.is_absolute() else root.resolve()
    root = config.cache_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    backend = create_storage_backend(config)
    backend.initialize()
    registry = root / "data" / "zoning_registry.json"
    try:
        restored = backend.pull_runtime_bundle(root)
    except StorageBackendError:
        if registry.is_file():
            return root
        raise
    if not restored:
        registry.parent.mkdir(parents=True, exist_ok=True)
        seed = json.loads((PROJECT_ROOT / "data" / "zoning_registry.json").read_text(encoding="utf-8"))
        seed.pop("source_manager", None)
        seed["documents"] = {
            document_id: record
            for document_id, record in seed.get("documents", {}).items()
            if not record.get("upload_id")
            and not record.get("uploader_session_id")
            and record.get("storage_mode") != "local_staging"
        }
        registry.write_text(json.dumps(seed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return root


def clear_runtime_project_root_cache() -> None:
    runtime_project_root.cache_clear()
