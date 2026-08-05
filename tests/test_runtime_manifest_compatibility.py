from __future__ import annotations

import json
from pathlib import Path
import shutil

import pytest

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import ManagedRegulatorySource
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService
from src.storage_backend import RUNTIME_MANIFEST, StorageBackendError, normalize_runtime_manifest
from tests.test_storage_backend import MemorySupabase, pdf_bytes


@pytest.mark.parametrize(("manifest", "revision", "runtime_version"), [
    ({"version": 4}, 4, None),
    ({"version": "4"}, 4, None),
    ({"version": "runtime-fdd434acb4d5"}, 0, "runtime-fdd434acb4d5"),
    ({"manifest_schema_version": 2, "revision": 7, "runtime_version": "runtime-current"}, 7, "runtime-current"),
    ({}, 0, None),
])
def test_normalize_runtime_manifest_legacy_and_v2(manifest, revision, runtime_version):
    normalized = normalize_runtime_manifest(manifest)
    assert normalized["manifest_schema_version"] == 2
    assert normalized["revision"] == revision
    assert normalized["runtime_version"] == runtime_version


def test_unknown_manifest_version_fails_with_schema_error():
    with pytest.raises(StorageBackendError, match="unsupported legacy version"):
        normalize_runtime_manifest({"version": "release-candidate"})


def _runtime(tmp_path: Path) -> Path:
    root = tmp_path / "runtime"
    target = root / "data" / "zoning_registry.json"
    target.parent.mkdir(parents=True)
    target.write_text('{"documents": {}}', encoding="utf-8")
    return root


def test_legacy_runtime_id_push_normalizes_increments_and_preserves_id(tmp_path):
    backend = MemorySupabase()
    backend.objects[RUNTIME_MANIFEST] = json.dumps({"version": "runtime-fdd434acb4d5", "files": []}).encode()
    manifest = backend.push_runtime_bundle(_runtime(tmp_path))
    assert manifest == json.loads(backend.objects[RUNTIME_MANIFEST])
    assert manifest["manifest_schema_version"] == 2
    assert manifest["revision"] == 1
    assert manifest["runtime_version"] == "runtime-fdd434acb4d5"
    assert "version" not in manifest


@pytest.mark.parametrize("legacy_version", [4, "4", "runtime-fdd434acb4d5"])
def test_pull_accepts_all_legacy_manifest_versions(tmp_path, legacy_version):
    backend = MemorySupabase()
    root = _runtime(tmp_path / "source")
    current = backend.push_runtime_bundle(root)
    legacy = dict(current)
    legacy.pop("manifest_schema_version", None)
    legacy.pop("revision", None)
    legacy.pop("runtime_version", None)
    legacy["version"] = legacy_version
    backend.objects[RUNTIME_MANIFEST] = json.dumps(legacy).encode()
    destination = tmp_path / "destination"
    assert backend.pull_runtime_bundle(destination)
    assert (destination / "data" / "zoning_registry.json").is_file()


def test_manifest_failure_preserves_old_pointer_and_removes_pending_object(tmp_path):
    class AtomicMemory(MemorySupabase):
        def delete_object(self, object_path):
            self.objects.pop(str(object_path), None)

    backend = AtomicMemory()
    root = _runtime(tmp_path)
    backend.push_runtime_bundle(root)
    previous = backend.objects[RUNTIME_MANIFEST]
    original_write = backend.write_bytes

    def fail_active(path, data, content_type=None, overwrite=False):
        if path == RUNTIME_MANIFEST:
            raise StorageBackendError("active pointer failed")
        return original_write(path, data, content_type, overwrite)

    backend.write_bytes = fail_active
    with pytest.raises(StorageBackendError, match="active pointer"):
        backend.push_runtime_bundle(root)
    assert backend.objects[RUNTIME_MANIFEST] == previous
    assert not any(path.startswith("runtime/manifest.pending-") for path in backend.objects)


def test_manifest_metadata_publish_failure_rolls_back_active_pointer(tmp_path, monkeypatch):
    backend = MemorySupabase()
    root = _runtime(tmp_path)
    backend.push_runtime_bundle(root)
    previous = backend.objects[RUNTIME_MANIFEST]
    monkeypatch.setattr(backend, "_request", lambda *_a, **_k: (_ for _ in ()).throw(StorageBackendError("metadata publish failed")))
    with pytest.raises(StorageBackendError, match="metadata publish"):
        backend.push_runtime_bundle(root)
    assert backend.objects[RUNTIME_MANIFEST] == previous


def test_create_draft_succeeds_under_legacy_runtime_manifest_without_changing_production_index(tmp_path):
    backend = MemorySupabase()
    registry_path = tmp_path / "runtime" / "data" / "zoning_registry.json"
    registry_path.parent.mkdir(parents=True)
    shutil.copy2(DEFAULT_REGISTRY_PATH, registry_path)
    backend.objects[RUNTIME_MANIFEST] = json.dumps({"version": "runtime-fdd434acb4d5", "files": []}).encode()
    service = SourceManagerService(SourceManagerRepository(registry_path, storage_backend=backend))
    before = service.repository.load()["source_manager"]["production_index"].copy()
    created = service.create_draft_source(
        ManagedRegulatorySource(document_id="legacy_manifest_draft", document_title="Legacy manifest PDF", uploaded_by="owner"),
        filename="plan.pdf", data=pdf_bytes(), content_type="application/pdf",
    )
    manifest = json.loads(backend.objects[RUNTIME_MANIFEST])
    assert created["document_id"] == "legacy_manifest_draft"
    assert created["activation_status"] == "Draft"
    assert manifest["revision"] == 1 and manifest["runtime_version"] == "runtime-fdd434acb4d5"
    assert service.repository.load()["source_manager"]["production_index"] == before


def test_registry_save_failure_cleans_new_untracked_original(tmp_path, monkeypatch):
    class CleanupMemory(MemorySupabase):
        def delete_object(self, object_path):
            self.objects.pop(str(object_path), None)

    backend = CleanupMemory()
    registry_path = tmp_path / "data" / "zoning_registry.json"
    registry_path.parent.mkdir()
    shutil.copy2(DEFAULT_REGISTRY_PATH, registry_path)
    service = SourceManagerService(SourceManagerRepository(registry_path, storage_backend=backend))
    monkeypatch.setattr(service.repository, "save", lambda *_a, **_k: (_ for _ in ()).throw(StorageBackendError("registry failed")))
    with pytest.raises(StorageBackendError, match="registry failed"):
        service.create_draft_source(
            ManagedRegulatorySource(document_id="orphan_candidate", document_title="Orphan", uploaded_by="owner"),
            filename="orphan.pdf", data=pdf_bytes(), content_type="application/pdf",
        )
    assert not backend.exists("sources/orphan_candidate/original/orphan.pdf")
    assert backend.get_source("orphan_candidate") is None


def test_publish_failure_keeps_original_when_pending_source_row_is_traceable(tmp_path, monkeypatch):
    backend = MemorySupabase()
    registry_path = tmp_path / "data" / "zoning_registry.json"
    registry_path.parent.mkdir()
    shutil.copy2(DEFAULT_REGISTRY_PATH, registry_path)
    service = SourceManagerService(SourceManagerRepository(registry_path, storage_backend=backend))
    monkeypatch.setattr(backend, "push_runtime_bundle", lambda *_a, **_k: (_ for _ in ()).throw(StorageBackendError("publish failed")))
    with pytest.raises(StorageBackendError, match="publish failed") as caught:
        service.create_draft_source(
            ManagedRegulatorySource(document_id="traceable_pending", document_title="Pending", uploaded_by="owner"),
            filename="pending.pdf", data=pdf_bytes(), content_type="application/pdf",
        )
    assert getattr(caught.value, "error_reference", None)
    assert backend.exists("sources/traceable_pending/original/pending.pdf")
    assert backend.get_source("traceable_pending") is not None
