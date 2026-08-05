"""Resolve and prepare the project-shaped runtime used by cloud and local code."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Any

from src.storage_backend import RUNTIME_MANIFEST, StorageBackend, StorageBackendError, StorageConfig, create_storage_backend, normalize_runtime_manifest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class RuntimeBootstrapError(StorageBackendError):
    """Raised when the authoritative cloud runtime cannot be hydrated safely."""

    def __init__(self, message: str, *, filename: str | None = None):
        self.filename = filename
        detail = f" Missing required runtime file: {filename}." if filename else ""
        super().__init__(message + detail)


def _active_manifest(backend: StorageBackend) -> dict[str, Any]:
    if not backend.exists(RUNTIME_MANIFEST):
        raise RuntimeBootstrapError("Cloud Source Store has no active runtime manifest.", filename=RUNTIME_MANIFEST)
    try:
        manifest = json.loads(backend.read_bytes(RUNTIME_MANIFEST))
    except (OSError, ValueError, TypeError) as exc:
        raise RuntimeBootstrapError("Cloud Source Store active manifest is invalid.", filename=RUNTIME_MANIFEST) from exc
    try:
        manifest = normalize_runtime_manifest(manifest)
    except StorageBackendError as exc:
        raise RuntimeBootstrapError("Cloud Source Store active runtime manifest schema is invalid.") from exc
    paths = {str(item.get("path") or "") for item in manifest.get("files") or []}
    if "data/zoning_registry.json" not in paths:
        raise RuntimeBootstrapError("Cloud Source Store runtime is incomplete.", filename="data/zoning_registry.json")
    if not any(path.endswith("zoning_chunks.sqlite3") for path in paths):
        raise RuntimeBootstrapError("Cloud Source Store runtime is incomplete.", filename="zoning_chunks.sqlite3")
    return manifest


def _prepare_writable_runtime_directories(root: Path) -> None:
    for relative in (
        "storage/source_manager/staging",
        "storage/source_manager/artifacts",
        "storage/source_manager/test_indexes",
        "storage/source_manager/production_indexes",
        "storage/source_manager/uploads",
        "storage/indexes/source_manager_test",
        "storage/tmp/uploads",
    ):
        (root / relative).mkdir(parents=True, exist_ok=True)
    (root / "storage/source_manager/operation_errors.jsonl").parent.mkdir(parents=True, exist_ok=True)


def prepare_cloud_runtime(backend: StorageBackend, config: StorageConfig) -> tuple[Path, dict[str, Any]]:
    """Hydrate a versioned cache completely before Source Manager construction."""
    manifest = _active_manifest(backend)
    cache_version = manifest.get("runtime_version") or f"revision-{manifest['revision']}"
    root = config.cache_dir.resolve() / str(cache_version)
    root.parent.mkdir(parents=True, exist_ok=True)
    for item in manifest.get("files") or []:
        logical = str(item.get("path") or "")
        object_path = str(item.get("object_path") or f"runtime/files/{logical}")
        if not backend.exists(object_path):
            raise RuntimeBootstrapError("Cloud Source Store runtime object is missing.", filename=logical)
    try:
        restored = backend.pull_runtime_bundle(root)
    except StorageBackendError as exc:
        raise RuntimeBootstrapError("Cloud Source Store runtime hydration failed.") from exc
    if not restored:
        raise RuntimeBootstrapError("Cloud Source Store runtime hydration did not complete.")
    registry_path = root / "data/zoning_registry.json"
    if not registry_path.is_file():
        raise RuntimeBootstrapError("Hydrated runtime is incomplete.", filename=str(registry_path))
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeBootstrapError("Hydrated registry is invalid.", filename=str(registry_path)) from exc
    index_value = registry.get("source_manager", {}).get("production_index", {}).get("path")
    index_path = root / str(index_value) if index_value else None
    if index_path is None or not index_path.is_file() or index_path.stat().st_size == 0:
        raise RuntimeBootstrapError("Hydrated production index is unavailable.", filename=str(index_path or "zoning_chunks.sqlite3"))
    _prepare_writable_runtime_directories(root)
    return root, manifest


@lru_cache(maxsize=1)
def runtime_project_root() -> Path:
    config = StorageConfig.from_sources()
    if config.mode == "local":
        root = config.local_data_dir
        return (PROJECT_ROOT / root).resolve() if not root.is_absolute() else root.resolve()
    backend = create_storage_backend(config)
    backend.initialize()
    return prepare_cloud_runtime(backend, config)[0]


def clear_runtime_project_root_cache() -> None:
    runtime_project_root.cache_clear()
