from __future__ import annotations

import json
from pathlib import Path
import shutil
import sqlite3

import pytest

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import ManagedRegulatorySource
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService
from src.storage_backend import RUNTIME_MANIFEST, StorageBackendError, normalize_runtime_manifest
from src.storage_backend import StorageConfig
from src.runtime_environment import prepare_cloud_runtime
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


def test_missing_active_index_is_rebuilt_and_pointer_switched_atomically(tmp_path, monkeypatch):
    backend = MemorySupabase()
    root = tmp_path / "published"
    registry = {
        "documents": {"doc": {"document_id": "doc", "status": "active"}},
        "source_manager": {"production_index": {
            "version": "runtime-old", "document_ids": ["doc"],
            "path": "storage/source_manager/production_indexes/runtime-old/zoning_chunks.sqlite3",
        }},
    }
    registry_path = root / "data/zoning_registry.json"
    registry_path.parent.mkdir(parents=True)
    registry_path.write_text(json.dumps(registry), encoding="utf-8")
    chunks = root / "storage/source_manager/artifacts/doc/chunks.jsonl"
    chunks.parent.mkdir(parents=True)
    chunks.write_text(json.dumps({"chunk_id": "doc:1", "document_id": "doc", "text": "zoning rule"}) + "\n", encoding="utf-8")
    index = root / registry["source_manager"]["production_index"]["path"]
    from src.zoning_retrieval import rebuild_index
    rebuild_index(chunks.parent, index)
    old_manifest = backend.push_runtime_bundle(root)
    missing = next(item for item in old_manifest["files"] if item["path"].endswith("zoning_chunks.sqlite3"))
    backend.objects.pop(missing["object_path"])
    monkeypatch.setenv("NUIC_RUNTIME_SELF_HEAL_ENABLED", "true")
    config = StorageConfig(mode="supabase", supabase_url="https://example.supabase.co",
                           supabase_secret_key="secret", bucket="private", cache_dir=tmp_path / "cache")
    hydrated, manifest = prepare_cloud_runtime(backend, config)
    assert manifest["runtime_version"].startswith("runtime-")
    assert manifest["runtime_version"] != "runtime-old"
    assert (hydrated / "data/zoning_registry.json").is_file()
    assert (hydrated / json.loads((hydrated / "data/zoning_registry.json").read_text())["source_manager"]["production_index"]["path"]).is_file()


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
    assert manifest == {"version": "runtime-fdd434acb4d5", "files": []}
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


def test_draft_persistence_does_not_publish_runtime_bundle(tmp_path, monkeypatch):
    backend = MemorySupabase()
    registry_path = tmp_path / "data" / "zoning_registry.json"
    registry_path.parent.mkdir()
    shutil.copy2(DEFAULT_REGISTRY_PATH, registry_path)
    service = SourceManagerService(SourceManagerRepository(registry_path, storage_backend=backend))
    monkeypatch.setattr(backend, "push_runtime_bundle", lambda *_a, **_k: (_ for _ in ()).throw(StorageBackendError("publish failed")))
    created = service.create_draft_source(
        ManagedRegulatorySource(document_id="traceable_pending", document_title="Pending", uploaded_by="owner"),
        filename="pending.pdf", data=pdf_bytes(), content_type="application/pdf",
    )
    assert created["activation_status"] == "Draft"
    assert backend.exists("sources/traceable_pending/original/pending.pdf")
    assert backend.get_source("traceable_pending") is not None


def test_missing_artifact_is_reuploaded_even_when_manifest_hash_matches(tmp_path):
    backend = MemorySupabase()
    root = _runtime(tmp_path)
    manifest = backend.push_runtime_bundle(root)
    item = next(entry for entry in manifest["files"] if entry["path"] == "data/zoning_registry.json")
    backend.objects.pop(item["object_path"])
    backend.push_runtime_bundle(root)
    assert backend.objects[item["object_path"]] == (root / item["path"]).read_bytes()


def _runtime_with_index(tmp_path: Path, *, valid=True, required=None) -> Path:
    root = tmp_path / "runtime-index"
    index_relative = "storage/source_manager/production_indexes/candidate/zoning_chunks.sqlite3"
    index = root / index_relative
    index.parent.mkdir(parents=True)
    if valid:
        with sqlite3.connect(index) as connection:
            connection.execute("CREATE TABLE zoning_chunks (document_id TEXT, text TEXT)")
            connection.execute("INSERT INTO zoning_chunks VALUES ('required_doc', 'zoning')")
    else:
        index.write_bytes(b"not sqlite")
    registry = root / "data" / "zoning_registry.json"
    registry.parent.mkdir(parents=True)
    registry.write_text(json.dumps({"source_manager": {"production_index": {
        "path": index_relative, "document_ids": required if required is not None else ["required_doc"]
    }}}), encoding="utf-8")
    return root


def test_candidate_quick_check_failure_cannot_publish_pointer(tmp_path):
    backend = MemorySupabase()
    backend.objects[RUNTIME_MANIFEST] = json.dumps({"version": 1, "files": []}).encode()
    previous = backend.objects[RUNTIME_MANIFEST]
    with pytest.raises(StorageBackendError, match="validation failed"):
        backend.push_runtime_bundle(_runtime_with_index(tmp_path, valid=False))
    assert backend.objects[RUNTIME_MANIFEST] == previous


def test_missing_required_document_cannot_publish_pointer(tmp_path):
    backend = MemorySupabase()
    previous = json.dumps({"version": 1, "files": []}).encode()
    backend.objects[RUNTIME_MANIFEST] = previous
    with pytest.raises(StorageBackendError, match="missing required documents"):
        backend.push_runtime_bundle(_runtime_with_index(tmp_path, required=["other_doc"]))
    assert backend.objects[RUNTIME_MANIFEST] == previous


def test_uploaded_hash_mismatch_cannot_publish_pointer(tmp_path):
    class CorruptUpload(MemorySupabase):
        def write_bytes(self, object_path, data, content_type=None, overwrite=False):
            super().write_bytes(object_path, data, content_type, overwrite)
            if str(object_path).endswith("zoning_chunks.sqlite3"):
                self.objects[str(object_path)] = b"corrupt"

    backend = CorruptUpload()
    previous = json.dumps({"version": 1, "files": []}).encode()
    backend.objects[RUNTIME_MANIFEST] = previous
    with pytest.raises(StorageBackendError, match="SHA-256"):
        backend.push_runtime_bundle(_runtime_with_index(tmp_path))
    assert backend.objects[RUNTIME_MANIFEST] == previous
