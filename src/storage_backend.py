"""Persistence backends for local development and Streamlit Cloud.

The domain code continues to work against a project-shaped runtime directory.
Cloud persistence synchronizes that directory only after a successful registry
save, so the runtime manifest remains the publication pointer.
"""

from __future__ import annotations

from dataclasses import dataclass
from contextlib import contextmanager
from contextlib import suppress
from datetime import datetime, timezone
from hashlib import sha256
import json
import mimetypes
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
import threading
import time
import logging
from typing import Any, Protocol
from urllib.parse import quote
from uuid import NAMESPACE_URL, uuid4, uuid5

import requests


RUNTIME_MANIFEST = "runtime/manifest.json"
RUNTIME_MANIFEST_SCHEMA_VERSION = 2
RUNTIME_PATHS = (
    "data/zoning_registry.json",
    "storage/source_manager",
    "storage/source_documents/managed",
    "storage/indexes/source_manager_test",
)


class StorageConfigurationError(RuntimeError):
    """Raised when a selected persistence backend is not safely configured."""


class StorageBackendError(RuntimeError):
    """Raised when durable storage could not complete an operation."""


class OperationLockBusy(StorageBackendError):
    """A live distributed operation owns the requested lock."""


class StorageBackendConsistencyError(StorageBackendError):
    """Supabase returned a transiently inconsistent durable-lock view."""


class StorageBackendTemporarilyUnavailable(StorageBackendError):
    """A transient transport failure should be retried only after cooldown."""


_SUPABASE_INITIALIZATION: dict[tuple[str, str], tuple[str, float]] = {}
_SUPABASE_INITIALIZATION_LOCK = threading.Lock()
LOGGER = logging.getLogger("nuic.storage")


def normalize_runtime_manifest(manifest: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize legacy runtime manifests without conflating IDs and revisions."""
    raw = dict(manifest or {})
    version = raw.get("version")
    revision_value = raw.get("revision", raw.get("generation"))
    runtime_version = raw.get("runtime_version")

    if revision_value is None:
        if isinstance(version, int) and not isinstance(version, bool):
            revision_value = version
        elif isinstance(version, str) and version.isdecimal():
            revision_value = int(version)
        elif isinstance(version, str) and version.startswith("runtime-"):
            revision_value = 0
            runtime_version = runtime_version or version
        elif version in {None, ""}:
            revision_value = 0
        else:
            raise StorageBackendError("Runtime manifest has an unsupported legacy version value.")

    if not isinstance(revision_value, int) or isinstance(revision_value, bool) or revision_value < 0:
        raise StorageBackendError("Runtime manifest revision must be a non-negative integer.")
    if runtime_version is not None and (
        not isinstance(runtime_version, str)
        or not re.fullmatch(r"[A-Za-z0-9._-]+", runtime_version)
    ):
        raise StorageBackendError("Runtime manifest runtime_version is invalid.")
    schema = raw.get("manifest_schema_version", 1)
    if not isinstance(schema, int) or isinstance(schema, bool) or schema < 1:
        raise StorageBackendError("Runtime manifest schema version is invalid.")
    return {
        "manifest_schema_version": RUNTIME_MANIFEST_SCHEMA_VERSION,
        "revision": revision_value,
        "runtime_version": runtime_version,
        "updated_at": raw.get("updated_at"),
        "files": list(raw.get("files") or []),
    }


class StorageBackend(Protocol):
    mode: str

    def initialize(self) -> None: ...
    def list_sources(self) -> list[dict[str, Any]]: ...
    def get_source(self, source_id: str) -> dict[str, Any] | None: ...
    def save_source(self, source: dict[str, Any]) -> None: ...
    def save_artifact(self, artifact: dict[str, Any]) -> None: ...
    def delete_source(self, source_id: str) -> None: ...
    def read_bytes(self, object_path: str) -> bytes: ...
    def write_bytes(self, object_path: str, data: bytes, content_type: str | None = None, overwrite: bool = False) -> None: ...
    def exists(self, object_path: str) -> bool: ...
    def delete_object(self, object_path: str) -> None: ...
    def list_objects(self, prefix: str) -> list[str]: ...
    def pull_runtime_bundle(self, destination: Path) -> bool: ...
    def push_runtime_bundle(self, source: Path) -> dict[str, Any]: ...
    def usage(self) -> dict[str, int]: ...
    def artifact_count(self) -> int: ...
    def operation_lock(self, key: str): ...


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_object_path(value: str) -> str:
    raw = str(value).replace("\\", "/")
    if raw.startswith("/") or raw.endswith("/") or "//" in raw:
        raise StorageBackendError("Object path escapes the storage root.")
    path = PurePosixPath(raw)
    if not raw or path.is_absolute() or path.anchor or ".." in path.parts:
        raise StorageBackendError("Object path escapes the storage root.")
    if any(not part or not re.fullmatch(r"[A-Za-z0-9._-]+", part) for part in path.parts):
        raise StorageBackendError("Object path contains unsafe characters.")
    return path.as_posix()


def safe_filename(value: str) -> str:
    name = Path(value).name
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    if not safe or name != value or ".." in safe:
        raise StorageBackendError("Object filename is unsafe.")
    return safe


def source_object_path(source_id: str, category: str, filename: str) -> str:
    identifier = re.sub(r"[^A-Za-z0-9_-]+", "_", source_id).strip("_")
    if not identifier or identifier != source_id:
        raise StorageBackendError("Source ID is unsafe for object storage.")
    parts = ["sources", identifier]
    if category:
        parts.append(category)
    parts.append(safe_filename(filename))
    return safe_object_path("/".join(parts))


@dataclass(frozen=True)
class StorageConfig:
    mode: str = "local"
    supabase_url: str = ""
    supabase_secret_key: str = ""
    bucket: str = "nuic-agent-data"
    local_data_dir: Path = Path(".")
    cache_dir: Path = Path(tempfile.gettempdir()) / "nuic-agent"
    max_upload_mb: int = 50

    @classmethod
    def from_sources(cls) -> "StorageConfig":
        values: dict[str, Any] = {}
        try:
            import streamlit as st
            for key in ("NUIC_STORAGE_MODE", "SUPABASE_URL", "SUPABASE_SECRET_KEY", "SUPABASE_BUCKET", "NUIC_LOCAL_DATA_DIR", "NUIC_CACHE_DIR", "NUIC_MAX_UPLOAD_MB"):
                try:
                    if key in st.secrets:
                        values[key] = st.secrets[key]
                except Exception:
                    break
        except Exception:
            pass
        for key in ("NUIC_STORAGE_MODE", "SUPABASE_URL", "SUPABASE_SECRET_KEY", "SUPABASE_BUCKET", "NUIC_LOCAL_DATA_DIR", "NUIC_CACHE_DIR", "NUIC_MAX_UPLOAD_MB"):
            if os.environ.get(key) is not None:
                values[key] = os.environ[key]
        mode = str(values.get("NUIC_STORAGE_MODE", "local")).strip().casefold()
        if mode not in {"local", "supabase"}:
            raise StorageConfigurationError("NUIC_STORAGE_MODE must be local or supabase.")
        config = cls(
            mode=mode,
            supabase_url=str(values.get("SUPABASE_URL", "")).strip().rstrip("/"),
            supabase_secret_key=str(values.get("SUPABASE_SECRET_KEY", "")).strip(),
            bucket=str(values.get("SUPABASE_BUCKET", "nuic-agent-data")).strip(),
            local_data_dir=Path(str(values.get("NUIC_LOCAL_DATA_DIR", "."))),
            cache_dir=Path(str(values.get("NUIC_CACHE_DIR", Path(tempfile.gettempdir()) / "nuic-agent"))),
            max_upload_mb=int(values.get("NUIC_MAX_UPLOAD_MB", 50)),
        )
        if config.mode == "supabase" and (not config.supabase_url or not config.supabase_secret_key or not config.bucket):
            raise StorageConfigurationError("Supabase storage is selected but required server-side configuration is missing.")
        return config


class LocalStorageBackend:
    mode = "local"

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def _path(self, object_path: str) -> Path:
        target = (self.root / safe_object_path(object_path)).resolve()
        if target != self.root and self.root not in target.parents:
            raise StorageBackendError("Object path escapes the storage root.")
        return target

    def initialize(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    def list_sources(self) -> list[dict[str, Any]]:
        root = self._path("sources")
        if not root.exists():
            return []
        output = []
        for path in root.glob("*/metadata.json"):
            output.append(json.loads(path.read_text(encoding="utf-8")))
        return output

    def get_source(self, source_id: str) -> dict[str, Any] | None:
        path = self._path(source_object_path(source_id, "", "metadata.json").replace("//", "/"))
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def save_source(self, source: dict[str, Any]) -> None:
        source_id = str(source.get("document_id") or source.get("source_id") or "")
        path = self._path(f"sources/{source_id}/metadata.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(path, json.dumps(source, ensure_ascii=False, indent=2).encode())

    def save_artifact(self, artifact: dict[str, Any]) -> None:
        return None

    def delete_source(self, source_id: str) -> None:
        metadata = self._path(f"sources/{source_id}/metadata.json")
        if metadata.exists():
            metadata.unlink()

    def read_bytes(self, object_path: str) -> bytes:
        return self._path(object_path).read_bytes()

    def write_bytes(self, object_path: str, data: bytes, content_type: str | None = None, overwrite: bool = False) -> None:
        target = self._path(object_path)
        if target.exists() and not overwrite:
            if sha256(target.read_bytes()).digest() == sha256(data).digest():
                return
            raise StorageBackendError("Object already exists with different content.")
        target.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(target, data)

    def exists(self, object_path: str) -> bool:
        return self._path(object_path).is_file()

    def delete_object(self, object_path: str) -> None:
        path = self._path(object_path)
        if path.exists():
            path.unlink()

    def list_objects(self, prefix: str) -> list[str]:
        base = self._path(prefix)
        if base.is_file():
            return [safe_object_path(prefix)]
        if not base.exists():
            return []
        return sorted(path.relative_to(self.root).as_posix() for path in base.rglob("*") if path.is_file())

    def pull_runtime_bundle(self, destination: Path) -> bool:
        return False

    def push_runtime_bundle(self, source: Path) -> dict[str, Any]:
        return {"manifest_schema_version": RUNTIME_MANIFEST_SCHEMA_VERSION, "revision": 0,
                "runtime_version": "local", "updated_at": _utc_now(), "files": []}

    def usage(self) -> dict[str, int]:
        relative_files = _runtime_files(self.root)
        files = [self.root / relative for relative in relative_files]
        return {
            "object_count": len(files),
            "total_bytes": sum(path.stat().st_size for path in files),
            "source_count": len(self.list_sources()),
        }

    def artifact_count(self) -> int:
        return 0

    @contextmanager
    def operation_lock(self, key: str):
        yield


class SupabaseStorageBackend:
    mode = "supabase"

    def __init__(self, config: StorageConfig, *, session: requests.Session | Any | None = None):
        if config.mode != "supabase":
            raise StorageConfigurationError("SupabaseStorageBackend requires supabase mode.")
        self.config = config
        self.session = session or requests.Session()

    @property
    def _headers(self) -> dict[str, str]:
        return {"apikey": self.config.supabase_secret_key, "Authorization": f"Bearer {self.config.supabase_secret_key}"}

    def _request(self, method: str, url: str, **kwargs):
        headers = dict(self._headers)
        headers.update(kwargs.pop("headers", {}))
        try:
            response = self.session.request(method, url, headers=headers, timeout=30, **kwargs)
            response.raise_for_status()
            return response
        except Exception as exc:
            raise StorageBackendError(f"Supabase {method} operation failed.") from exc

    def _object_url(self, object_path: str) -> str:
        encoded = "/".join(quote(part, safe="") for part in safe_object_path(object_path).split("/"))
        return f"{self.config.supabase_url}/storage/v1/object/{quote(self.config.bucket, safe='')}/{encoded}"

    def initialize(self) -> None:
        key = (self.config.supabase_url, self.config.bucket)
        cooldown = max(1, int(os.getenv("NUIC_SUPABASE_INITIALIZE_COOLDOWN_SECONDS", "45")))
        with _SUPABASE_INITIALIZATION_LOCK:
            state = _SUPABASE_INITIALIZATION.get(key)
            if state and state[0] == "READY":
                return
            if state and state[0] == "TEMPORARILY_UNAVAILABLE" and time.monotonic() - state[1] < cooldown:
                raise StorageBackendTemporarilyUnavailable("Supabase initialization is temporarily unavailable.")
        try:
            self._request("GET", f"{self.config.supabase_url}/storage/v1/bucket/{quote(self.config.bucket, safe='')}")
        except StorageBackendError as exc:
            cause = exc.__cause__
            if isinstance(cause, (requests.exceptions.ConnectTimeout, requests.exceptions.ReadTimeout,
                                  requests.exceptions.ConnectionError, RecursionError)):
                with _SUPABASE_INITIALIZATION_LOCK:
                    _SUPABASE_INITIALIZATION[key] = ("TEMPORARILY_UNAVAILABLE", time.monotonic())
                raise StorageBackendTemporarilyUnavailable("Supabase initialization is temporarily unavailable.") from exc
            raise
        with _SUPABASE_INITIALIZATION_LOCK:
            _SUPABASE_INITIALIZATION[key] = ("READY", time.monotonic())

    def list_sources(self) -> list[dict[str, Any]]:
        response = self._request("GET", f"{self.config.supabase_url}/rest/v1/sources?select=*&order=updated_at.asc")
        return list(response.json())

    def get_source(self, source_id: str) -> dict[str, Any] | None:
        response = self._request("GET", f"{self.config.supabase_url}/rest/v1/sources?source_id=eq.{quote(source_id, safe='')}&select=*&limit=1")
        rows = response.json()
        return rows[0] if rows else None

    def save_source(self, source: dict[str, Any]) -> None:
        source_id = str(source.get("document_id") or source.get("source_id") or "")
        payload = {
            "source_id": source_id,
            "name": source.get("document_title") or source_id,
            "source_type": source.get("document_type") or source.get("source_type") or "unclassified",
            "authority": source.get("authority"),
            "effective_date": source.get("effective_date"),
            "applicable_zone": (source.get("applicable_zones") or [None])[0],
            "version": source.get("version") or source.get("index_version"),
            "status": source.get("activation_status") or source.get("status") or "Draft",
            "is_active": str(source.get("activation_status") or source.get("status")).casefold() == "active",
            "original_url": source.get("document_url") or source.get("source_url"),
            "storage_path": source.get("local_path") or source.get("stored_file_path"),
            "content_hash": source.get("current_content_hash") or source.get("content_hash") or source.get("file_hash"),
            "metadata_json": source,
            "updated_at": source.get("updated_at") or _utc_now(),
            "last_indexed_at": source.get("activated_at"),
            "last_error": (source.get("processing_result") or {}).get("error"),
        }
        self._request("POST", f"{self.config.supabase_url}/rest/v1/sources?on_conflict=source_id", json=payload, headers={"Prefer": "resolution=merge-duplicates,return=minimal", "Content-Type": "application/json"})
        processing_status = source.get("processing_status") or source.get("ingestion_status")
        if processing_status:
            updated_at = source.get("updated_at") or payload["updated_at"]
            run_id = str(uuid5(NAMESPACE_URL, f"nuic:{source_id}:{processing_status}:{updated_at}"))
            self._request(
                "POST",
                f"{self.config.supabase_url}/rest/v1/source_processing_runs?on_conflict=run_id",
                json={
                    "run_id": run_id,
                    "source_id": source_id,
                    "status": str(processing_status),
                    "stage": str(source.get("activation_status") or source.get("status") or processing_status),
                    "index_version": source.get("index_version"),
                    "error_message": (source.get("processing_result") or {}).get("error"),
                    "details_json": source.get("processing_result") or {},
                    "started_at": source.get("created_at") or updated_at,
                    "completed_at": updated_at if str(processing_status).casefold() not in {"processing", "in_progress"} else None,
                    "updated_at": updated_at,
                },
                headers={"Prefer": "resolution=merge-duplicates,return=minimal", "Content-Type": "application/json"},
            )

    def save_artifact(self, artifact: dict[str, Any]) -> None:
        self._request(
            "POST",
            f"{self.config.supabase_url}/rest/v1/source_artifacts?on_conflict=object_path",
            json=artifact,
            headers={"Prefer": "resolution=merge-duplicates,return=minimal", "Content-Type": "application/json"},
        )

    def delete_source(self, source_id: str) -> None:
        self._request("DELETE", f"{self.config.supabase_url}/rest/v1/sources?source_id=eq.{quote(source_id, safe='')}")

    def read_bytes(self, object_path: str) -> bytes:
        return self._request("GET", self._object_url(object_path)).content

    def write_bytes(self, object_path: str, data: bytes, content_type: str | None = None, overwrite: bool = False) -> None:
        if self.exists(object_path):
            if self.read_bytes(object_path) == data:
                return
            if not overwrite:
                raise StorageBackendError("Object already exists with different content.")
        method = "PUT" if overwrite else "POST"
        self._request(method, self._object_url(object_path), data=data, headers={"Content-Type": content_type or "application/octet-stream", "x-upsert": "true" if overwrite else "false"})

    def exists(self, object_path: str) -> bool:
        try:
            self.read_bytes(object_path)
            return True
        except StorageBackendError:
            return False

    def delete_object(self, object_path: str) -> None:
        self._request("DELETE", f"{self.config.supabase_url}/storage/v1/object/{quote(self.config.bucket, safe='')}", json={"prefixes": [safe_object_path(object_path)]}, headers={"Content-Type": "application/json"})

    def list_objects(self, prefix: str) -> list[str]:
        clean = safe_object_path(prefix)
        response = self._request("POST", f"{self.config.supabase_url}/storage/v1/object/list/{quote(self.config.bucket, safe='')}", json={"prefix": clean, "limit": 1000, "offset": 0}, headers={"Content-Type": "application/json"})
        return sorted(f"{clean}/{item['name']}" for item in response.json() if item.get("name"))

    def pull_runtime_bundle(self, destination: Path) -> bool:
        if not self.exists(RUNTIME_MANIFEST):
            return False
        manifest = normalize_runtime_manifest(json.loads(self.read_bytes(RUNTIME_MANIFEST)))
        files = manifest.get("files") or []
        if not files:
            raise StorageBackendError("The remote runtime manifest is empty.")
        staged = destination.parent / f"{destination.name}.download-{os.getpid()}-{uuid4().hex[:8]}"
        if staged.exists():
            import shutil
            shutil.rmtree(staged)
        staged.mkdir(parents=True)
        try:
            for item in files:
                relative = safe_object_path(str(item["path"]))
                object_path = safe_object_path(
                    str(item.get("object_path") or f"runtime/files/{relative}")
                )
                data = self.read_bytes(object_path)
                if sha256(data).hexdigest() != item["sha256"]:
                    raise StorageBackendError("Downloaded runtime artifact failed SHA-256 validation.")
                if "size" in item and len(data) != int(item["size"]):
                    raise StorageBackendError("Downloaded runtime artifact failed size validation.")
                target = staged / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    _atomic_write(target, data)
                except OSError as exc:
                    raise StorageBackendError(
                        "Downloaded runtime artifact could not be written atomically."
                    ) from exc
            if destination.exists():
                for path in staged.rglob("*"):
                    if path.is_file():
                        target = destination / path.relative_to(staged)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        os.replace(path, target)
            else:
                os.replace(staged, destination)
            return True
        finally:
            import shutil
            shutil.rmtree(staged, ignore_errors=True)

    def push_runtime_bundle(self, source: Path) -> dict[str, Any]:
        existing: dict[str, Any] = {}
        existing_payload: bytes | None = None
        if self.exists(RUNTIME_MANIFEST):
            existing_payload = self.read_bytes(RUNTIME_MANIFEST)
            existing = json.loads(existing_payload)
        normalized = normalize_runtime_manifest(existing)
        _validate_candidate_runtime(source)
        prior = {item["path"]: item for item in normalized["files"]}
        files: list[dict[str, Any]] = []
        for relative in _runtime_files(source):
            data = (source / relative).read_bytes()
            digest = sha256(data).hexdigest()
            object_path = f"runtime/files/{relative}"
            item = {"path": relative, "object_path": object_path, "sha256": digest, "size": len(data), "content_type": mimetypes.guess_type(relative)[0] or "application/octet-stream"}
            files.append(item)
            if prior.get(relative, {}).get("sha256") != digest or not self.exists(object_path):
                self.write_bytes(object_path, data, item["content_type"], overwrite=True)
            uploaded = self.read_bytes(object_path)
            if len(uploaded) != len(data) or sha256(uploaded).hexdigest() != digest:
                raise StorageBackendError("Uploaded runtime artifact failed SHA-256 verification.")
        if not files:
            raise StorageBackendError("Refusing to publish an empty runtime bundle.")
        candidate_registry = json.loads((source / "data/zoning_registry.json").read_text(encoding="utf-8"))
        candidate_version = candidate_registry.get("source_manager", {}).get("production_index", {}).get("version")
        if not isinstance(candidate_version, str) or not re.fullmatch(r"runtime-[A-Za-z0-9._-]+", candidate_version):
            candidate_version = None
        manifest = {"manifest_schema_version": RUNTIME_MANIFEST_SCHEMA_VERSION,
                    "revision": normalized["revision"] + 1,
                    "runtime_version": candidate_version or normalized["runtime_version"],
                    "updated_at": _utc_now(), "files": files}
        payload = json.dumps(manifest, separators=(",", ":")).encode()
        # Validate a temporary object before replacing the active pointer.  A
        # failure before the final upsert leaves the previous manifest intact.
        pending_path = f"runtime/manifest.pending-{uuid4().hex}.json"
        try:
            self.write_bytes(pending_path, payload, "application/json", overwrite=False)
            verified = normalize_runtime_manifest(json.loads(self.read_bytes(pending_path)))
            if verified != manifest:
                raise StorageBackendError("Staged runtime manifest verification failed.")
            self.write_bytes(RUNTIME_MANIFEST, payload, "application/json", overwrite=True)
        finally:
            with suppress(Exception):
                self.delete_object(pending_path)
        try:
            self._request("POST", f"{self.config.supabase_url}/rest/v1/runtime_manifests?on_conflict=manifest_key", json={"manifest_key": "production", "version": manifest["revision"], "manifest_json": manifest, "updated_at": manifest["updated_at"]}, headers={"Prefer": "resolution=merge-duplicates,return=minimal", "Content-Type": "application/json"})
        except Exception:
            # The object manifest is the hydration pointer. Restore it if the
            # metadata publication cannot commit.
            if existing_payload is None:
                self.delete_object(RUNTIME_MANIFEST)
            else:
                self.write_bytes(RUNTIME_MANIFEST, existing_payload, "application/json", overwrite=True)
            raise
        return manifest

    def usage(self) -> dict[str, int]:
        sources = self.list_sources()
        manifest = json.loads(self.read_bytes(RUNTIME_MANIFEST)) if self.exists(RUNTIME_MANIFEST) else {"files": []}
        return {"object_count": len(manifest["files"]), "total_bytes": sum(int(item.get("size", 0)) for item in manifest["files"]), "source_count": len(sources)}

    def artifact_count(self) -> int:
        response = self._request(
            "GET",
            f"{self.config.supabase_url}/rest/v1/source_artifacts?select=object_path",
        )
        return len(response.json())

    @contextmanager
    def operation_lock(self, key: str):
        from datetime import timedelta

        lock_key = safe_object_path(key).replace("/", "-")
        owner = str(uuid4())
        now = datetime.now(timezone.utc)
        endpoint = f"{self.config.supabase_url}/rest/v1/operation_locks"

        def request(method: str, url: str, **kwargs):
            headers = dict(self._headers)
            headers.update(kwargs.pop("headers", {}))
            try:
                return self.session.request(method, url, headers=headers, timeout=30, **kwargs)
            except Exception as exc:
                raise StorageBackendError(f"Supabase {method} operation failed.") from exc

        payload = {"lock_key": lock_key, "owner_id": owner, "acquired_at": now.isoformat(),
                   "expires_at": (now + timedelta(minutes=10)).isoformat()}
        response = request("POST", endpoint, json=payload, headers={"Content-Type": "application/json"})
        if getattr(response, "status_code", 200) == 409:
            lookup_url = f"{endpoint}?lock_key=eq.{quote(lock_key, safe='')}&select=lock_key,owner_id,expires_at&limit=2"
            existing = request("GET", lookup_url)
            if getattr(existing, "status_code", 200) >= 300:
                raise StorageBackendError("Supabase operation-lock lookup failed.")
            rows = existing.json() or []
            if not rows:
                time.sleep(0.2)
                existing = request("GET", lookup_url)
                if getattr(existing, "status_code", 200) >= 300:
                    raise StorageBackendConsistencyError("Supabase operation-lock lookup failed after conflict.")
                rows = existing.json() or []
                if not rows:
                    raise StorageBackendConsistencyError("Supabase operation-lock conflict had no lock record after bounded re-read.")
            if len(rows) != 1:
                raise StorageBackendConsistencyError("Supabase operation-lock lookup returned an ambiguous lock state.")
            expires_at = datetime.fromisoformat(str(rows[0]["expires_at"]).replace("Z", "+00:00"))
            if expires_at > now:
                raise OperationLockBusy("A durable storage operation is already in progress.")
            removed = request("DELETE", f"{endpoint}?lock_key=eq.{quote(lock_key, safe='')}&owner_id=eq.{quote(str(rows[0]['owner_id']), safe='')}&expires_at=lte.{quote(now.isoformat(), safe='')}")
            if getattr(removed, "status_code", 200) >= 300:
                raise StorageBackendError("Supabase expired operation-lock recovery failed.")
            response = request("POST", endpoint, json=payload, headers={"Content-Type": "application/json"})
            if getattr(response, "status_code", 200) == 409:
                raise OperationLockBusy("A durable storage operation is already in progress.")
        if getattr(response, "status_code", 200) >= 300:
            try:
                response.raise_for_status()
            except Exception as exc:
                raise StorageBackendError("Supabase operation-lock acquisition failed.") from exc
            raise StorageBackendError("Supabase operation-lock acquisition failed.")
        try:
            yield
        finally:
            try:
                released = request("DELETE", f"{endpoint}?lock_key=eq.{quote(lock_key, safe='')}&owner_id=eq.{quote(owner, safe='')}")
                if getattr(released, "status_code", 200) >= 300:
                    raise StorageBackendError("Supabase operation-lock release failed.")
            except StorageBackendError:
                pass


def _runtime_files(root: Path) -> list[str]:
    output: set[str] = set()
    for value in RUNTIME_PATHS:
        path = root / value
        if path.is_file():
            output.add(value)
        elif path.is_dir():
            output.update(item.relative_to(root).as_posix() for item in path.rglob("*") if item.is_file())
    return sorted(output)


def _validate_candidate_runtime(root: Path) -> None:
    """Fail closed before uploading a referenced production SQLite index."""
    registry_path = root / "data" / "zoning_registry.json"
    if not registry_path.is_file():
        return
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        raise StorageBackendError("Candidate runtime registry is invalid.") from exc
    production = registry.get("source_manager", {}).get("production_index", {})
    index_value = production.get("path")
    if not index_value:
        return
    index_path = root / safe_object_path(str(index_value))
    if not index_path.is_file():
        raise StorageBackendError("Candidate runtime production index is missing.")
    import sqlite3
    try:
        with sqlite3.connect(index_path) as connection:
            quick_check = connection.execute("PRAGMA quick_check").fetchone()
            if not quick_check or quick_check[0] != "ok":
                raise StorageBackendError("Candidate runtime SQLite quick_check failed.")
            row_count = int(connection.execute("SELECT COUNT(*) FROM zoning_chunks").fetchone()[0])
            if row_count < 1:
                raise StorageBackendError("Candidate runtime production index is empty.")
            required = set(str(item) for item in (production.get("document_ids") or []))
            present = {str(row[0]) for row in connection.execute("SELECT DISTINCT document_id FROM zoning_chunks")}
            counts = {str(row[0]): int(row[1]) for row in connection.execute(
                "SELECT document_id, COUNT(*) FROM zoning_chunks GROUP BY document_id"
            )}
            missing = sorted(required - present)
            LOGGER.info(
                "candidate_runtime_validation candidate_path=%s quick_check=%s candidate_row_count=%d "
                "required_document_ids=%s present_document_ids=%s missing_document_ids=%s document_id_counts=%s",
                index_path, quick_check[0], row_count, sorted(required), sorted(present), missing, counts,
            )
            if required:
                if missing:
                    raise StorageBackendError("Candidate runtime production index is missing required documents.")
    except StorageBackendError:
        raise
    except Exception as exc:
        raise StorageBackendError("Candidate runtime production index validation failed.") from exc


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        with suppress(FileNotFoundError):
            temporary.unlink()


def create_storage_backend(config: StorageConfig | None = None) -> StorageBackend:
    selected = config or StorageConfig.from_sources()
    if selected.mode == "local":
        return LocalStorageBackend(selected.local_data_dir)
    if os.environ.get("NUIC_ENVIRONMENT", "").casefold() == "test":
        raise StorageConfigurationError(
            "Supabase backend creation is disabled in the test environment."
        )
    return SupabaseStorageBackend(selected)
