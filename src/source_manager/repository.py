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
        self.storage_backend = storage_backend or create_storage_backend()
        self.storage_backend.initialize()
        self.degraded_mode = False
        if self.storage_backend.mode == "supabase" and requested_path.resolve() == DEFAULT_REGISTRY_PATH.resolve():
            config = StorageConfig.from_sources()
            runtime_root = config.cache_dir.resolve()
            runtime_root.mkdir(parents=True, exist_ok=True)
            self.path = runtime_root / "data" / "zoning_registry.json"
            try:
                restored = self.storage_backend.pull_runtime_bundle(runtime_root)
            except StorageBackendError:
                if not self.path.is_file():
                    raise
                self.degraded_mode = True
                restored = True
            if not restored:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(DEFAULT_REGISTRY_PATH, self.path)
                self._push_seed_runtime(runtime_root)
        else:
            self.path = requested_path

    def _push_seed_runtime(self, runtime_root: Path) -> None:
        self.storage_backend.push_runtime_bundle(runtime_root)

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
        if self.storage_backend.mode == "supabase":
            with self.storage_backend.operation_lock("runtime/publish"):
                for document_id, raw in registry.get("documents", {}).items():
                    if raw.get("uploader_session_id") or raw.get("upload_id"):
                        source = deepcopy(raw)
                        source.setdefault("document_id", document_id)
                        with self.storage_backend.operation_lock(f"sources/{document_id}"):
                            artifacts = self._persist_source_objects(document_id, source, registry)
                            self.storage_backend.save_source(source)
                            for artifact in artifacts:
                                self.storage_backend.save_artifact(artifact)
                self.storage_backend.push_runtime_bundle(self.path.parent.parent)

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
