"""Resolve and prepare the project-shaped runtime used by cloud and local code."""

from __future__ import annotations

from functools import lru_cache
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
import logging
import threading
from hashlib import sha256
from uuid import uuid4
from typing import Any

from src.storage_backend import RUNTIME_MANIFEST, OperationLockBusy, StorageBackend, StorageBackendError, StorageConfig, create_storage_backend, normalize_runtime_manifest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FALLBACK_DOCUMENT_IDS = {"jersey_city_ldo", "jackson_hill_rdp", "journal_square_2060_rdp"}
_DEGRADED_BOOTSTRAP: tuple[float, "RuntimeBootstrapStatus"] | None = None
_BOOTSTRAP_LOCAL = threading.local()
LOGGER = logging.getLogger("nuic.runtime")
_REPAIR_FAILURES: dict[str, float] = {}


@dataclass(frozen=True)
class RuntimeBootstrapStatus:
    cloud_runtime_healthy: bool
    property_analysis_ready: bool
    source_registry_ready: bool
    source_object_storage_ready: bool
    source_submission_ready: bool
    source_processing_ready: bool
    production_publication_ready: bool
    fallback_index_available: bool
    fallback_index_path: str | None
    active_runtime_version: str | None
    active_index_path: str | None
    repair_attempted: bool
    repair_succeeded: bool
    safe_error_reference: str | None
    safe_user_message: str | None
    runtime_root: Path | None

    # Compatibility aliases keep callers focused on capabilities rather than
    # storage implementation details.
    @property
    def cloud_runtime_ready(self) -> bool:
        return self.cloud_runtime_healthy

    @property
    def analysis_fallback_ready(self) -> bool:
        return self.fallback_index_available


def _validated_bundled_index(root: Path = PROJECT_ROOT) -> Path | None:
    index = root / "storage/indexes/zoning_chunks.sqlite3"
    if not index.is_file() or index.stat().st_size == 0:
        return None
    import sqlite3
    try:
        with sqlite3.connect(index) as connection:
            if connection.execute("PRAGMA quick_check").fetchone() != ("ok",):
                return None
            if int(connection.execute("SELECT COUNT(*) FROM zoning_chunks").fetchone()[0]) < 1:
                return None
            present = {str(row[0]) for row in connection.execute("SELECT DISTINCT document_id FROM zoning_chunks")}
            if not REQUIRED_FALLBACK_DOCUMENT_IDS.issubset(present):
                return None
    except Exception:
        return None
    return index


def ensure_bundled_canonical_runtime() -> tuple[Path, Path] | None:
    """Build a validated, read-only fallback from committed canonical chunks.

    The SQLite product is intentionally ephemeral: clean deployments receive
    source JSONL from Git, never a test-generated or workspace-local index.
    """
    chunks = PROJECT_ROOT / "storage" / "chunks"
    registry_source = PROJECT_ROOT / "data" / "zoning_registry.json"
    chunk_paths = [chunks / f"{document_id}.jsonl" for document_id in sorted(REQUIRED_FALLBACK_DOCUMENT_IDS)]
    if not registry_source.is_file() or any(not path.is_file() for path in chunk_paths):
        return None
    digest = sha256()
    for path in chunk_paths:
        digest.update(path.name.encode("utf-8")); digest.update(path.read_bytes())
    root = Path(tempfile.gettempdir()) / "nuic-bundled-runtime-v2" / digest.hexdigest()[:20]
    index = root / "storage" / "indexes" / "zoning_chunks.sqlite3"
    if _validated_bundled_index(root) is None:
        root.mkdir(parents=True, exist_ok=True)
        canonical_chunks = root / "canonical_chunks"
        canonical_chunks.mkdir(parents=True, exist_ok=True)
        for path in chunk_paths:
            shutil.copy2(path, canonical_chunks / path.name)
        (root / "data").mkdir(parents=True, exist_ok=True)
        registry = json.loads(registry_source.read_text(encoding="utf-8"))
        production = registry.setdefault("source_manager", {}).setdefault("production_index", {})
        production.update({"version": "bundled-canonical", "path": "storage/indexes/zoning_chunks.sqlite3",
                           "document_ids": sorted(REQUIRED_FALLBACK_DOCUMENT_IDS)})
        (root / "data" / "zoning_registry.json").write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        build_verified_canonical_index(canonical_chunks, index)
    return (root, index) if _validated_bundled_index(root) else None


def canonical_chunk_diagnostics(chunks_root: Path) -> dict[str, Any]:
    """Verify the committed core chunks before either fallback or repair uses them."""
    documents: dict[str, dict[str, Any]] = {}
    for document_id in sorted(REQUIRED_FALLBACK_DOCUMENT_IDS):
        path = chunks_root / f"{document_id}.jsonl"
        rows: list[dict[str, Any]] = []
        if path.is_file() and path.stat().st_size:
            try:
                rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            except (OSError, ValueError):
                rows = []
        ids = sorted({str(row.get("document_id") or "") for row in rows if row.get("document_id")})
        documents[document_id] = {"exists": path.is_file(), "size": path.stat().st_size if path.is_file() else 0,
                                  "row_count": len(rows), "document_ids": ids}
    invalid = [document_id for document_id, detail in documents.items()
               if not detail["exists"] or not detail["row_count"] or document_id not in detail["document_ids"]]
    LOGGER.info("canonical_chunks_root=%s canonical_chunk_files=%s canonical_document_ids=%s",
                chunks_root, documents, sorted(REQUIRED_FALLBACK_DOCUMENT_IDS))
    if invalid:
        raise RuntimeBootstrapError("Canonical repair baseline is invalid.", filename=", ".join(invalid))
    return documents


def build_verified_canonical_index(chunks_root: Path, output_index: Path) -> Path:
    """Single core-index builder used by fallback and production self-heal."""
    canonical_chunk_diagnostics(chunks_root)
    from src.zoning_retrieval import rebuild_index
    rebuild_index(chunks_root, output_index)
    import sqlite3
    with sqlite3.connect(output_index) as connection:
        quick_check = connection.execute("PRAGMA quick_check").fetchone()
        present = {str(row[0]) for row in connection.execute("SELECT DISTINCT document_id FROM zoning_chunks")}
    if quick_check != ("ok",) or not REQUIRED_FALLBACK_DOCUMENT_IDS.issubset(present):
        raise RuntimeBootstrapError("Canonical index validation failed.", filename=output_index.name)
    return output_index


def bootstrap_runtime_nonfatal() -> RuntimeBootstrapStatus:
    global _DEGRADED_BOOTSTRAP
    config = StorageConfig.from_sources()
    cooldown = max(0, int(os.getenv("NUIC_RUNTIME_REPAIR_COOLDOWN_SECONDS", "300")))
    if _DEGRADED_BOOTSTRAP and time.monotonic() - _DEGRADED_BOOTSTRAP[0] < cooldown:
        LOGGER.info(
            "runtime_bootstrap cooldown_hit=True cooldown_remaining_seconds=%d repair_lock_attempted=False",
            max(0, int(cooldown - (time.monotonic() - _DEGRADED_BOOTSTRAP[0]))),
        )
        return _DEGRADED_BOOTSTRAP[1]
    if getattr(_BOOTSTRAP_LOCAL, "in_progress", False):
        fallback_runtime = ensure_bundled_canonical_runtime()
        fallback = fallback_runtime[1] if fallback_runtime else None
        LOGGER.warning("runtime_bootstrap reentrant=True repair_lock_attempted=False")
        return _DEGRADED_BOOTSTRAP[1] if _DEGRADED_BOOTSTRAP else RuntimeBootstrapStatus(
            False, fallback is not None, True, True, True, True, False,
            fallback is not None, str(fallback) if fallback else None, None, None,
            False, False, None, "Cloud source updates are temporarily unavailable.",
            fallback_runtime[0] if fallback_runtime else None,
        )
    if config.mode == "local":
        root = config.local_data_dir.resolve()
        fallback = _validated_bundled_index(root)
        return RuntimeBootstrapStatus(
            False, fallback is not None, True, True, True, True, True,
            fallback is not None, str(fallback) if fallback else None, "bundled", None,
            False, False, None, None, root,
        )
    attempt_id = uuid4().hex[:12]
    _BOOTSTRAP_LOCAL.in_progress = True
    LOGGER.info("runtime_bootstrap_attempt_id=%s cooldown_hit=False repair_lock_attempted=False", attempt_id)
    try:
        backend = create_storage_backend(config)
        backend.initialize()
        root, manifest = prepare_cloud_runtime(backend, config)
        registry = json.loads((root / "data/zoning_registry.json").read_text(encoding="utf-8"))
        relative = registry.get("source_manager", {}).get("production_index", {}).get("path")
        fallback_runtime = ensure_bundled_canonical_runtime()
        fallback = fallback_runtime[1] if fallback_runtime else None
        return RuntimeBootstrapStatus(
            True, True, True, True, True, True, True,
            fallback is not None, str(fallback) if fallback else None,
            manifest.get("runtime_version"), str(root / relative) if relative else None,
            False, False, None, None, root,
        )
    except OperationLockBusy:
        fallback_runtime = ensure_bundled_canonical_runtime()
        fallback = fallback_runtime[1] if fallback_runtime else None
        status = RuntimeBootstrapStatus(
            False, fallback is not None, True, True, True, True, False,
            fallback is not None, str(fallback) if fallback else None, None, None,
            True, False, None, "Cloud runtime repair is already in progress.",
            fallback_runtime[0] if fallback_runtime else None,
        )
        _DEGRADED_BOOTSTRAP = (time.monotonic(), status)
        LOGGER.info("runtime_bootstrap_attempt_id=%s repair_state=in_progress repair_lock_attempted=True", attempt_id)
        return status
    except Exception as exc:
        from src.source_manager.errors import record_operation_error
        fingerprint = sha256(
            f"{type(exc).__name__}:{getattr(exc, 'runtime_version', '')}:{getattr(exc, 'object_path', '')}".encode()
        ).hexdigest()[:16]
        reference = record_operation_error(exc, operation="bootstrap_runtime_nonfatal",
                                           stage="automatic_runtime_repair",
                                           runtime_version=getattr(exc, "runtime_version", None),
                                           source_type="cloud_runtime", storage_bucket=config.bucket,
                                           object_path=getattr(exc, "object_path", None))
        fallback_runtime = ensure_bundled_canonical_runtime()
        fallback = fallback_runtime[1] if fallback_runtime else None
        # A broken production index is not evidence that the source registry
        # or object store is unavailable.  Keep those capabilities independent
        # so drafts can be persisted and processed while publication waits.
        status = RuntimeBootstrapStatus(
            False, fallback is not None, True, True, True, True, False,
            fallback is not None, str(fallback) if fallback else None,
            getattr(exc, "runtime_version", None), None,
            True, False, reference, "Cloud source updates are temporarily unavailable.",
            fallback_runtime[0] if fallback_runtime else None,
        )
        _DEGRADED_BOOTSTRAP = (time.monotonic(), status)
        LOGGER.error(
            "runtime_bootstrap_attempt_id=%s repair_fingerprint=%s cooldown_hit=False "
            "repair_lock_attempted=%s repair_attempt_started=%s error_reference=%s",
            attempt_id, fingerprint, bool(getattr(exc, "repair_lock_attempted", False)),
            bool(getattr(exc, "repair_attempt_started", False)), reference,
        )
        return status
    finally:
        _BOOTSTRAP_LOCAL.in_progress = False


class RuntimeBootstrapError(StorageBackendError):
    """Raised when the authoritative cloud runtime cannot be hydrated safely."""

    def __init__(self, message: str, *, filename: str | None = None, object_path: str | None = None,
                 runtime_version: str | None = None):
        self.filename = filename
        self.object_path = object_path
        self.runtime_version = runtime_version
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


def _repair_missing_production_index(
    backend: StorageBackend, config: StorageConfig, manifest: dict[str, Any], missing_logical: str
) -> dict[str, Any]:
    """Rebuild a missing active SQLite object without mutating the dangling runtime."""
    if not missing_logical.endswith("zoning_chunks.sqlite3"):
        raise RuntimeBootstrapError("Only a missing production index can be rebuilt automatically.", filename=missing_logical)
    repair_id = f"runtime-{uuid4().hex[:12]}"
    repair_root = config.cache_dir.resolve() / f"repair-{repair_id}"
    chunks_root = repair_root / "repair_chunks"
    try:
        with backend.operation_lock("runtime-self-heal"):
            for item in manifest.get("files") or []:
                logical = str(item.get("path") or "")
                if logical == missing_logical:
                    continue
                object_path = str(item.get("object_path") or f"runtime/files/{logical}")
                if not backend.exists(object_path):
                    raise RuntimeBootstrapError("Runtime repair input is missing.", filename=logical,
                                                object_path=object_path, runtime_version=str(manifest.get("runtime_version")))
                data = backend.read_bytes(object_path)
                from hashlib import sha256
                if sha256(data).hexdigest() != item.get("sha256"):
                    raise RuntimeBootstrapError("Runtime repair input failed SHA-256 validation.", filename=logical)
                target = repair_root / logical
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            registry_path = repair_root / "data/zoning_registry.json"
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
            chunks_root.mkdir(parents=True, exist_ok=True)
            for document_id in REQUIRED_FALLBACK_DOCUMENT_IDS:
                canonical = PROJECT_ROOT / "storage" / "chunks" / f"{document_id}.jsonl"
                if not canonical.is_file():
                    raise RuntimeBootstrapError("Canonical repair baseline is unavailable.", filename=canonical.name)
                shutil.copy2(canonical, chunks_root / canonical.name)
            canonical_chunk_diagnostics(chunks_root)
            chunk_files = [
                path for path in repair_root.rglob("*.jsonl")
                if path.name != "operation_errors.jsonl" and (path.name == "chunks.jsonl" or "chunks" in path.parts)
            ]
            if not chunk_files:
                raise RuntimeBootstrapError("Runtime repair has no verified chunk artifacts.")
            for index, path in enumerate(chunk_files):
                shutil.copy2(path, chunks_root / f"{index:06d}-{path.name}")
            production = registry.setdefault("source_manager", {}).setdefault("production_index", {})
            new_index = f"storage/source_manager/production_indexes/{repair_id}/zoning_chunks.sqlite3"
            production.update({"version": repair_id, "path": new_index,
                               "document_ids": sorted(REQUIRED_FALLBACK_DOCUMENT_IDS)})
            registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
            build_verified_canonical_index(chunks_root, repair_root / new_index)
            return backend.push_runtime_bundle(repair_root)
    finally:
        shutil.rmtree(repair_root, ignore_errors=True)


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
            if os.getenv("NUIC_RUNTIME_SELF_HEAL_ENABLED", "true").strip().casefold() in {"1", "true", "yes", "on"}:
                fingerprint = sha256(f"{cache_version}:{logical}".encode()).hexdigest()[:16]
                cooldown = max(0, int(os.getenv("NUIC_RUNTIME_REPAIR_COOLDOWN_SECONDS", "300")))
                failed_at = _REPAIR_FAILURES.get(fingerprint)
                if failed_at is not None and time.monotonic() - failed_at < cooldown:
                    remaining = max(0, int(cooldown - (time.monotonic() - failed_at)))
                    LOGGER.info(
                        "repair_fingerprint=%s cooldown_hit=True cooldown_remaining_seconds=%d "
                        "repair_lock_attempted=False repair_attempt_started=False",
                        fingerprint, remaining,
                    )
                    raise RuntimeBootstrapError(
                        "Cloud Source Store runtime repair is in cooldown.", filename=logical,
                        object_path=object_path, runtime_version=str(cache_version),
                    )
                try:
                    LOGGER.info("repair_fingerprint=%s cooldown_hit=False repair_lock_attempted=True repair_attempt_started=True", fingerprint)
                    _repair_missing_production_index(backend, config, manifest, logical)
                    return prepare_cloud_runtime(backend, config)
                except OperationLockBusy:
                    raise
                except Exception as exc:
                    _REPAIR_FAILURES[fingerprint] = time.monotonic()
                    raise RuntimeBootstrapError("Cloud Source Store runtime object is missing and automatic repair failed.",
                                                filename=logical, object_path=object_path,
                                                runtime_version=str(cache_version)) from exc
            raise RuntimeBootstrapError("Cloud Source Store runtime object is missing.", filename=logical,
                                        object_path=object_path, runtime_version=str(cache_version))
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
    status = bootstrap_runtime_nonfatal()
    if status.runtime_root is None:
        raise RuntimeBootstrapError("No validated regulatory runtime is available.")
    return status.runtime_root


def clear_runtime_project_root_cache() -> None:
    global _DEGRADED_BOOTSTRAP
    runtime_project_root.cache_clear()
    _DEGRADED_BOOTSTRAP = None
