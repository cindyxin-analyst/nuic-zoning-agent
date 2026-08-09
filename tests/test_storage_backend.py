from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sqlite3

import pytest
import pymupdf

from src.storage_backend import (
    LocalStorageBackend,
    RUNTIME_MANIFEST,
    StorageBackendError,
    StorageConfig,
    StorageConfigurationError,
    SupabaseStorageBackend,
    _atomic_write,
    safe_object_path,
    source_object_path,
)


def test_atomic_write_creates_nested_target_and_leaves_no_staging_file(tmp_path):
    target = tmp_path / "nested" / "manifest.json"
    _atomic_write(target, b'{"version": 1}')
    assert json.loads(target.read_text(encoding="utf-8")) == {"version": 1}
    assert list(target.parent.glob(f".{target.name}.*.tmp")) == []


def test_atomic_write_replaces_existing_target_without_leaving_staging_file(tmp_path):
    target = tmp_path / "runtime" / "manifest.json"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"old")
    _atomic_write(target, b"new")
    assert target.read_bytes() == b"new"
    assert list(target.parent.glob(f".{target.name}.*.tmp")) == []


def test_atomic_write_replace_failure_preserves_target_and_cleans_staging(tmp_path, monkeypatch):
    target = tmp_path / "manifest.json"
    target.write_bytes(b"old")
    monkeypatch.setattr("src.storage_backend.os.replace", lambda *_args: (_ for _ in ()).throw(PermissionError(13, "denied")))
    with pytest.raises(PermissionError):
        _atomic_write(target, b"new")
    assert target.read_bytes() == b"old"
    assert list(target.parent.glob(f".{target.name}.*.tmp")) == []


def test_atomic_write_closes_handle_before_replace_and_uses_unique_staging_names(tmp_path, monkeypatch):
    target = tmp_path / "manifest.json"
    replacements = []
    original_replace = __import__("os").replace

    def check_closed(source, destination):
        # Windows permits replacement only after the mkstemp descriptor is
        # closed; exclusive open confirms that contract before replacement.
        with open(source, "ab"):
            pass
        replacements.append(Path(source).name)
        return original_replace(source, destination)

    monkeypatch.setattr("src.storage_backend.os.replace", check_closed)
    _atomic_write(target, b"one")
    _atomic_write(target, b"two")
    assert target.read_bytes() == b"two"
    assert len(replacements) == 2 and len(set(replacements)) == 2
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService
from src.schemas.source_manager import ManagedRegulatorySource


class Response:
    def __init__(self, *, data=None, content=b"", status=200):
        self._data = [] if data is None else data
        self.content = content
        self.status_code = status

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("request failed")


class Session:
    def __init__(self):
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return Response(data=[])


class MemorySupabase(SupabaseStorageBackend):
    def __init__(self):
        super().__init__(StorageConfig(mode="supabase", supabase_url="https://example.supabase.co", supabase_secret_key="server-secret", bucket="private"), session=Session())
        self.objects: dict[str, bytes] = {}
        self.sources: dict[str, dict] = {}

    def initialize(self):
        return None

    def exists(self, object_path):
        return safe_object_path(object_path) in self.objects

    def read_bytes(self, object_path):
        try:
            return self.objects[safe_object_path(object_path)]
        except KeyError as exc:
            raise StorageBackendError("missing object") from exc

    def write_bytes(self, object_path, data, content_type=None, overwrite=False):
        path = safe_object_path(object_path)
        if path in self.objects and self.objects[path] != data and not overwrite:
            raise StorageBackendError("different content")
        self.objects[path] = data

    def save_source(self, source):
        self.sources[source["document_id"]] = dict(source)

    def get_source(self, source_id):
        return self.sources.get(source_id)

    def list_sources(self):
        return list(self.sources.values())

    def _request(self, method, url, **kwargs):
        return Response(data=[])


def pdf_bytes() -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Uploaded zoning source with height guidance.")
    data = document.tobytes()
    document.close()
    return data


def test_storage_configuration_local_default(monkeypatch):
    for key in ("NUIC_STORAGE_MODE", "SUPABASE_URL", "SUPABASE_SECRET_KEY", "SUPABASE_BUCKET"):
        monkeypatch.delenv(key, raising=False)
    assert StorageConfig.from_sources().mode == "local"


def test_supabase_configuration_fails_closed_without_secret(monkeypatch):
    monkeypatch.setenv("NUIC_STORAGE_MODE", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    with pytest.raises(StorageConfigurationError, match="missing"):
        StorageConfig.from_sources()


@pytest.mark.parametrize("path", ("../secret", "/absolute", "source/../../secret", "source/unsafe name"))
def test_object_path_traversal_and_unsafe_names_rejected(path):
    with pytest.raises(StorageBackendError):
        safe_object_path(path)


def test_local_backend_round_trip_and_non_overwrite(tmp_path):
    backend = LocalStorageBackend(tmp_path)
    backend.initialize()
    backend.write_bytes("sources/a/original/plan.pdf", b"one")
    assert backend.read_bytes("sources/a/original/plan.pdf") == b"one"
    backend.write_bytes("sources/a/original/plan.pdf", b"one")
    with pytest.raises(StorageBackendError, match="different content"):
        backend.write_bytes("sources/a/original/plan.pdf", b"two")


def test_supabase_client_keeps_secret_in_server_headers_only():
    session = Session()
    backend = SupabaseStorageBackend(StorageConfig(mode="supabase", supabase_url="https://example.supabase.co", supabase_secret_key="server-secret", bucket="private"), session=session)
    backend.initialize()
    _, url, kwargs = session.calls[0]
    assert "server-secret" not in url
    assert kwargs["headers"]["Authorization"] == "Bearer server-secret"


def test_supabase_processing_run_uuid_import_and_instantiation():
    session = Session()
    backend = SupabaseStorageBackend(StorageConfig(mode="supabase", supabase_url="https://example.supabase.co", supabase_secret_key="server-secret", bucket="private"), session=session)
    backend.save_source({
        "document_id": "managed_test",
        "document_title": "Managed Test",
        "processing_status": "processed_ready_for_testing",
        "updated_at": "2026-08-03T12:00:00+00:00",
    })
    assert len(session.calls) == 2
    assert session.calls[1][2]["json"]["run_id"]


def test_runtime_bundle_reboot_restore_and_hash_validation(tmp_path):
    backend = MemorySupabase()
    source = tmp_path / "source"
    registry = source / "data" / "zoning_registry.json"
    registry.parent.mkdir(parents=True)
    registry.write_text('{"documents": {}}', encoding="utf-8")
    manifest = backend.push_runtime_bundle(source)
    destination = tmp_path / "restored"
    assert backend.pull_runtime_bundle(destination)
    assert (destination / "data" / "zoning_registry.json").read_bytes() == registry.read_bytes()
    assert manifest["files"][0]["sha256"] == sha256(registry.read_bytes()).hexdigest()

    backend.objects["runtime/files/data/zoning_registry.json"] = b"tampered"
    with pytest.raises(StorageBackendError, match="SHA-256"):
        backend.pull_runtime_bundle(tmp_path / "rejected")


def test_failed_manifest_publish_preserves_previous_pointer(tmp_path):
    backend = MemorySupabase()
    source = tmp_path / "source"
    registry = source / "data" / "zoning_registry.json"
    registry.parent.mkdir(parents=True)
    registry.write_text('{"version": 1}', encoding="utf-8")
    backend.push_runtime_bundle(source)
    previous = backend.objects[RUNTIME_MANIFEST]
    registry.write_text('{"version": 2}', encoding="utf-8")

    original_write = backend.write_bytes
    def fail_manifest(path, data, content_type=None, overwrite=False):
        if path == RUNTIME_MANIFEST:
            raise StorageBackendError("manifest publish failed")
        original_write(path, data, content_type, overwrite)
    backend.write_bytes = fail_manifest

    with pytest.raises(StorageBackendError, match="manifest publish"):
        backend.push_runtime_bundle(source)
    assert backend.objects[RUNTIME_MANIFEST] == previous


def test_source_object_layout_is_stable():
    assert source_object_path("managed_test", "extracted", "document.json") == "sources/managed_test/extracted/document.json"


def test_source_manager_cloud_upload_duplicate_and_reboot_restore(tmp_path):
    registry_path = tmp_path / "runtime" / "data" / "zoning_registry.json"
    registry_path.parent.mkdir(parents=True)
    registry_path.write_bytes(Path("data/zoning_registry.json").read_bytes())
    backend = MemorySupabase()
    service = SourceManagerService(SourceManagerRepository(registry_path, storage_backend=backend))
    data = pdf_bytes()
    source = ManagedRegulatorySource(document_id="cloud_upload", document_title="Cloud upload", uploaded_by="owner", uploader_session_id="session")
    created = service.create_draft_source(source, filename="plan.pdf", data=data, content_type="application/pdf")
    assert created["created"]
    assert "cloud_upload" in backend.sources
    assert backend.objects["sources/cloud_upload/original/plan.pdf"] == data
    assert RUNTIME_MANIFEST not in backend.objects

    duplicate = ManagedRegulatorySource(document_id="cloud_upload_duplicate", document_title="Duplicate", uploaded_by="owner", uploader_session_id="session")
    result = service.create_draft_source(duplicate, filename="plan.pdf", data=data, content_type="application/pdf")
    assert result["document_id"] == "cloud_upload"
    assert "cloud_upload_duplicate" not in backend.sources

    # Draft metadata is durable independently of production publication.
    restored = SourceManagerRepository(registry_path, storage_backend=backend)
    assert restored.load()["documents"]["cloud_upload"]["activation_status"] == "Draft"


def test_cloud_upload_failure_does_not_report_saved_source(tmp_path):
    class FailingUpload(MemorySupabase):
        def write_bytes(self, object_path, data, content_type=None, overwrite=False):
            if str(object_path).startswith("sources/"):
                raise StorageBackendError("upload failed")
            super().write_bytes(object_path, data, content_type, overwrite)

    registry_path = tmp_path / "runtime" / "data" / "zoning_registry.json"
    registry_path.parent.mkdir(parents=True)
    registry_path.write_bytes(Path("data/zoning_registry.json").read_bytes())
    backend = FailingUpload()
    service = SourceManagerService(SourceManagerRepository(registry_path, storage_backend=backend))
    source = ManagedRegulatorySource(document_id="failed_upload", document_title="Failed", uploaded_by="owner", uploader_session_id="session")
    with pytest.raises(StorageBackendError, match="upload failed"):
        service.create_draft_source(source, filename="plan.pdf", data=pdf_bytes(), content_type="application/pdf")
    assert "failed_upload" not in backend.sources
    assert RUNTIME_MANIFEST not in backend.objects


def test_query_default_index_follows_restored_production_manifest(tmp_path, monkeypatch):
    runtime = tmp_path / "runtime"
    index = runtime / "storage" / "source_manager" / "production_indexes" / "v1" / "zoning_chunks.sqlite3"
    index.parent.mkdir(parents=True)
    connection = sqlite3.connect(index)
    connection.execute("CREATE TABLE zoning_chunks (text TEXT)")
    connection.execute("INSERT INTO zoning_chunks VALUES ('validated')")
    connection.commit()
    connection.close()
    registry = runtime / "data" / "zoning_registry.json"
    registry.parent.mkdir(parents=True)
    registry.write_text(json.dumps({"source_manager": {"production_index": {"path": index.relative_to(runtime).as_posix()}}}), encoding="utf-8")
    monkeypatch.setattr("src.runtime_environment.runtime_project_root", lambda: runtime)

    from src.zoning_retrieval import DEFAULT_INDEX_PATH, _resolve_project_path
    assert _resolve_project_path(None) == index
    assert _resolve_project_path(DEFAULT_INDEX_PATH) == DEFAULT_INDEX_PATH


def test_query_falls_back_to_bundled_canonical_index(tmp_path, monkeypatch):
    monkeypatch.setattr("src.runtime_environment.runtime_project_root", lambda: tmp_path)
    from src.zoning_retrieval import DEFAULT_INDEX_PATH, _resolve_project_path
    assert _resolve_project_path(None) == DEFAULT_INDEX_PATH


def test_cloud_without_hydrated_or_bundled_index_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("NUIC_STORAGE_MODE", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test-placeholder")
    monkeypatch.setattr("src.runtime_environment.runtime_project_root", lambda: tmp_path)
    import src.zoning_retrieval as retrieval
    monkeypatch.setattr(retrieval, "DEFAULT_INDEX_PATH", tmp_path / "missing.sqlite3")
    with pytest.raises(retrieval.ZoningIndexBootstrapError, match="hydration"):
        retrieval._resolve_project_path(None)
