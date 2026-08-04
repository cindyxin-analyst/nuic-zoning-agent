"""Resolve the durable project-shaped runtime used by query code."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import shutil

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
        shutil.copy2(PROJECT_ROOT / "data" / "zoning_registry.json", registry)
        backend.push_runtime_bundle(root)
    return root


def clear_runtime_project_root_cache() -> None:
    runtime_project_root.cache_clear()
