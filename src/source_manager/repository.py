from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

from src.document_resolver import DEFAULT_REGISTRY_PATH, load_registry, validate_registry
from src.storage_backend import (
    LocalStorageBackend,
    StorageBackend,
    StorageBackendError,
    StorageConfig,
    create_storage_backend,
    source_object_path,
)


class SourceManagerRepository:
    def __init__(
        self,
        registry_path: str | Path = DEFAULT_REGISTRY_PATH,
        *,
        storage_backend: StorageBackend | None = None,
    ):
        requested_path = Path(registry_path)
        if storage_backend is not None:
            self.storage_backend = storage_backend
        else:
            # A caller-provided registry (not the production default) denotes
            # an isolated local runtime.  Keep its objects beside that runtime
            # rather than leaking test/staging writes into the repository root.
            config = StorageConfig.from_sources()
            self.storage_backend = (
                LocalStorageBackend(requested_path.parent.parent)
                if config.mode == "local" and requested_path.resolve() != DEFAULT_REGISTRY_PATH.resolve()
                else create_storage_backend(config)
            )
        self.storage_backend.initialize()
        self.degraded_mode = False
        self.cloud_initialized = True
        self.bundled_seed_only = False
        self.persisted_source_count = 0
        if self.storage_backend.mode == "supabase" and requested_path.resolve() == DEFAULT_REGISTRY_PATH.resolve():
            from src.runtime_environment import PROJECT_ROOT, _prepare_writable_runtime_directories, prepare_cloud_runtime
            config = getattr(self.storage_backend, "config", None) or StorageConfig.from_sources()
            if os.environ.get("NUIC_CACHE_DIR"):
                from dataclasses import replace
                config = replace(config, cache_dir=Path(os.environ["NUIC_CACHE_DIR"]))
            try:
                runtime_root, manifest = prepare_cloud_runtime(self.storage_backend, config)
                self.path = runtime_root / "data" / "zoning_registry.json"
                self.runtime_manifest = manifest
            except Exception:
                # Registry and object storage remain independent of a damaged
                # active retrieval bundle.  This isolated cache must never
                # write an active runtime pointer.
                runtime_root = config.cache_dir.resolve() / "source-manager-degraded"
                self.path = runtime_root / "data" / "zoning_registry.json"
                if not self.path.is_file():
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(PROJECT_ROOT / "data" / "zoning_registry.json", self.path)
                _prepare_writable_runtime_directories(runtime_root)
                self.runtime_manifest = None
                self.cloud_initialized = False
                self.degraded_mode = True
            self._merge_persisted_sources()
        else:
            self.path = requested_path
            self.runtime_manifest = None

    def _push_seed_runtime(self, runtime_root: Path) -> None:
        self.storage_backend.push_runtime_bundle(runtime_root)

    @staticmethod
    def _bundled_seed() -> dict[str, Any]:
        seed = load_registry(DEFAULT_REGISTRY_PATH)
        seed.pop("source_manager", None)
        seed["documents"] = {
            document_id: record
            for document_id, record in seed.get("documents", {}).items()
            if not record.get("upload_id")
            and not record.get("uploader_session_id")
            and record.get("storage_mode") != "local_staging"
        }
        return seed

    def _write_bundled_seed(self, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(self._bundled_seed(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def _merge_persisted_sources(self) -> None:
        persisted = self.storage_backend.list_sources()
        self.persisted_source_count = len(persisted)
        if not persisted:
            return
        registry = load_registry(self.path)
        documents = registry.setdefault("documents", {})
        for row in persisted:
            record = row.get("metadata_json") if isinstance(row.get("metadata_json"), dict) else row
            document_id = str(record.get("document_id") or row.get("source_id") or "")
            if document_id:
                documents[document_id] = deepcopy(record)
                documents[document_id].setdefault("document_id", document_id)
        self.path.write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def cloud_diagnostics(self) -> dict[str, Any]:
        registry = self.load()
        production = registry.get("source_manager", {}).get("production_index", {})
        index_value = production.get("path")
        index_path = self.path.parent.parent / str(index_value) if index_value else None
        usage = self.storage_usage()
        return {
            "storage_mode": self.storage_backend.mode,
            "supabase_configured": self.storage_backend.mode == "supabase",
            "bucket_name": getattr(getattr(self.storage_backend, "config", None), "bucket", "local"),
            "persisted_source_count": self.persisted_source_count if self.storage_backend.mode == "supabase" else usage["source_count"],
            "artifact_count": self.storage_backend.artifact_count(),
            "active_manifest_found": self.cloud_initialized if self.storage_backend.mode == "supabase" else True,
            "production_index_hydrated": bool(index_path and index_path.is_file() and index_path.stat().st_size > 0),
            "active_index_version": production.get("version"),
            "runtime_version": (((self.runtime_manifest or {}).get("runtime_version")
                                 or f"revision-{self.runtime_manifest.get('revision', 0)}")
                                if self.runtime_manifest else None),
            "registry_path": str(self.path),
            "source_manager_root": str(self.path.parent.parent / "storage/source_manager"),
            "staging_root": str(self.path.parent.parent / "storage/source_manager/staging"),
            "artifact_root": str(self.path.parent.parent / "storage/source_manager/artifacts"),
            "operation_error_path": str(self.path.parent.parent / "storage/source_manager/operation_errors.jsonl"),
            "active_index_path": str(index_path) if index_path else None,
            "bundled_seed_only": self.bundled_seed_only,
        }

    def load(self) -> dict[str, Any]:
        data = load_registry(self.path)
        data.setdefault("source_manager", {}).setdefault("audit_log", [])
        data["source_manager"].setdefault("production_index", {"version": "legacy", "document_ids": []})
        data["source_manager"].setdefault("test_indexes", {})
        return data

    def save(self, registry: dict[str, Any]) -> None:
        """Persist drafts/metadata/artifacts without publishing a runtime."""
        validate_registry(registry)
        self._write_registry(registry)
        if self.storage_backend.mode == "supabase":
            for document_id, raw in registry.get("documents", {}).items():
                if raw.get("uploader_session_id") or raw.get("upload_id"):
                    source = deepcopy(raw)
                    source.setdefault("document_id", document_id)
                    with self.storage_backend.operation_lock(f"sources/{document_id}"):
                        artifacts = self._persist_source_objects(document_id, source, registry)
                        durable_source = deepcopy(source)
                        durable_source.pop("local_path", None)
                        durable_source.pop("stored_file_path", None)
                        original = next((item for item in artifacts if item.get("artifact_type") == "original"), None)
                        if original:
                            durable_source["storage_object_path"] = original["object_path"]
                        self.storage_backend.save_source(durable_source)
                        for artifact in artifacts:
                            self.storage_backend.save_artifact(artifact)

    def publish_runtime(self, registry: dict[str, Any]) -> None:
        """Publish only a validated candidate; pointer mutation is explicit."""
        self.save(registry)
        with self.storage_backend.operation_lock("runtime/publish"):
            self.storage_backend.push_runtime_bundle(self.path.parent.parent)

    def save_metadata_only(self, registry: dict[str, Any], source_id: str) -> None:
        """Persist one managed row without changing the active runtime manifest."""
        validate_registry(registry)
        record = registry.get("documents", {}).get(source_id)
        if record is None:
            raise KeyError(source_id)
        self._write_registry(registry)
        durable = deepcopy(record)
        durable.setdefault("document_id", source_id)
        durable.pop("local_path", None)
        durable.pop("stored_file_path", None)
        with self.storage_backend.operation_lock(f"sources/{source_id}"):
            self.storage_backend.save_source(durable)

    def _write_registry(self, registry: dict[str, Any]) -> None:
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

    def storage_usage(self) -> dict[str, int]:
        usage = self.storage_backend.usage()
        if self.storage_backend.mode == "local":
            usage["source_count"] = sum(
                1
                for item in self.load().get("documents", {}).values()
                if item.get("upload_id") or item.get("uploader_session_id")
            )
        return usage

    def _persist_source_objects(
        self,
        source_id: str,
        record: dict[str, Any],
        registry: dict[str, Any],
    ) -> list[dict[str, Any]]:
        root = self.path.parent.parent.resolve()
        artifacts: list[dict[str, Any]] = []

        def upload(object_path: str, local_path: Path, artifact_type: str, content_type: str) -> None:
            data = local_path.read_bytes()
            self.storage_backend.write_bytes(object_path, data, content_type, overwrite=True)
            artifacts.append({
                "source_id": source_id,
                "artifact_type": artifact_type,
                "object_path": object_path,
                "content_hash": sha256(data).hexdigest(),
                "size_bytes": len(data),
                "content_type": content_type,
                "version": record.get("index_version"),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            })

        local_value = record.get("local_path") or record.get("stored_file_path")
        if local_value:
            original = root / str(local_value)
            if original.is_file():
                upload(source_object_path(source_id, "original", original.name), original, "original", "application/octet-stream")
                if str(record.get("ingestion_type")) == "html" or original.suffix.casefold() in {".html", ".htm", ".txt"}:
                    website_name = "snapshot.html" if original.suffix.casefold() in {".html", ".htm"} else "content.txt"
                    upload(source_object_path(source_id, "website", website_name), original, "website_snapshot", "text/html" if website_name.endswith("html") else "text/plain")
        processing = record.get("processing_result") or {}
        extracted_value = processing.get("extracted_path")
        if extracted_value and (root / extracted_value).is_file():
            upload(source_object_path(source_id, "extracted", "document.json"), root / extracted_value, "extracted", "application/json")
        chunks_value = processing.get("chunks_path")
        if chunks_value and (root / chunks_value).is_dir():
            for chunk in (root / chunks_value).glob("*.jsonl"):
                upload(source_object_path(source_id, "chunks", chunk.name), chunk, "chunks", "application/x-ndjson")
        version = record.get("index_version")
        index_record = registry.get("source_manager", {}).get("test_indexes", {}).get(version, {})
        index_value = index_record.get("path")
        if index_value and (root / index_value).is_file():
            upload(source_object_path(source_id, "index", f"{version}.sqlite3"), root / index_value, "index", "application/vnd.sqlite3")
        self.storage_backend.write_bytes(
            source_object_path(source_id, "", "metadata.json"),
            json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode(),
            "application/json",
            overwrite=True,
        )
        return artifacts

    def transaction(self, operation):
        current = self.load()
        candidate = deepcopy(current)
        result = operation(candidate)
        self.save(candidate)
        return result
