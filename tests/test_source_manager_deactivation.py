from copy import deepcopy
from pathlib import Path
import json
import shutil

import pytest

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import SourceManagerRole
from src.source_manager.errors import SourceManagerError
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService
from src.storage_backend import LocalStorageBackend


@pytest.fixture(autouse=True)
def _enable_source_manager(monkeypatch):
    monkeypatch.setenv("NUIC_SOURCE_MANAGER_ENABLED", "true")


def _managed(source_id, digest, *, status="Active", chunks_path=None):
    return {
        "document_id": source_id,
        "document_title": "Local Historic Districts and Landmarks",
        "document_type": "supplemental_reference",
        "document_url": "https://example.gov/historic.pdf",
        "source_type": "supplemental",
        "legal_status": "adopted",
        "last_verified": "2026-08-04",
        "amendment_ids": [],
        "upload_id": f"upload-{source_id}",
        "uploader_session_id": "owner",
        "uploaded_by": "owner",
        "activation_status": status,
        "status": status.casefold(),
        "content_hash": digest,
        "current_content_hash": digest,
        "validation_status": "passed",
        "test_status": "passed",
        "golden_case_status": "passed",
        "test_index_status": "passed",
        "automated_test_status": "passed",
        "activation_mode": "provisional_supplemental",
        "processing_result": {"chunks_path": chunks_path} if chunks_path else {},
    }


def _service(tmp_path, documents, contributors):
    data = tmp_path / "data"
    data.mkdir()
    shutil.copy2(DEFAULT_REGISTRY_PATH, data / "zoning_registry.json")
    repository = SourceManagerRepository(
        data / "zoning_registry.json", storage_backend=LocalStorageBackend(tmp_path / "backend")
    )
    registry = repository.load()
    registry["documents"].update(documents)
    registry["source_manager"]["production_index"] = {
        "version": "prod-current", "document_ids": list(contributors), "path": "existing.sqlite3"
    }
    repository.save(registry)
    return SourceManagerService(repository)


def _write_chunks(tmp_path, source_id, text):
    relative = f"storage/source_manager/artifacts/{source_id}/chunks"
    root = tmp_path / relative
    root.mkdir(parents=True)
    (root / f"{source_id}.jsonl").write_text(json.dumps({
        "chunk_id": f"{source_id}:1", "document_id": source_id,
        "text": text, "section": "Section 1", "page": 1,
    }) + "\n", encoding="utf-8")
    return relative


def test_deactivate_noncontributor_duplicate_is_metadata_only(tmp_path):
    service = _service(tmp_path, {
        "contributor": _managed("contributor", "same"),
        "duplicate": _managed("duplicate", "same"),
    }, ["contributor"])
    before = deepcopy(service.repository.load()["source_manager"]["production_index"])
    result = service.deactivate_source("duplicate", user="owner", role=SourceManagerRole.SOURCE_MANAGER, reason="Duplicate")
    registry = service.repository.load()
    assert result["deactivation_mode"] == "metadata_only"
    assert registry["source_manager"]["production_index"] == before
    assert registry["documents"]["duplicate"]["activation_status"] == "Inactive"
    assert service.audit_log(source_id="duplicate")[-1]["action"] == "source_deactivated"


def test_deactivate_contributor_selects_active_duplicate_replacement(tmp_path):
    service = _service(tmp_path, {
        "contributor": _managed("contributor", "same"),
        "replacement": _managed("replacement", "same"),
    }, ["contributor"])
    result = service.deactivate_source("contributor", user="owner", role=SourceManagerRole.SOURCE_MANAGER, reason="Duplicate")
    registry = service.repository.load()
    assert result["replacement_contributor_id"] == "replacement"
    assert registry["source_manager"]["production_index"]["document_ids"] == ["replacement"]
    assert registry["source_manager"]["production_index"]["version"] == "prod-current"


def test_deactivate_last_unique_contributor_rebuilds_candidate(tmp_path):
    remaining_chunks = _write_chunks(tmp_path, "remaining", "remaining searchable regulation")
    target_chunks = _write_chunks(tmp_path, "target", "target content to remove")
    service = _service(tmp_path, {
        "target": _managed("target", "target-hash", chunks_path=target_chunks),
        "remaining": _managed("remaining", "remaining-hash", chunks_path=remaining_chunks),
    }, ["target", "remaining"])
    result = service.deactivate_source("target", user="owner", role=SourceManagerRole.SOURCE_MANAGER, reason="Outdated")
    production = service.repository.load()["source_manager"]["production_index"]
    assert result["deactivation_mode"] == "retrieval_changing"
    assert production["version"] != "prod-current"
    assert production["document_ids"] == ["remaining"]
    assert Path(service.repository.path.parent.parent / production["path"]).is_file()


def test_deactivate_already_inactive_is_idempotent(tmp_path):
    service = _service(tmp_path, {"target": _managed("target", "hash", status="Inactive")}, [])
    before = deepcopy(service.repository.load()["source_manager"]["production_index"])
    result = service.deactivate_source("target", user="owner", role=SourceManagerRole.SOURCE_MANAGER, reason="Outdated")
    assert result["deactivation_mode"] == "metadata_only"
    assert service.repository.load()["source_manager"]["production_index"] == before


def test_bundled_canonical_source_is_not_manageable(tmp_path):
    service = _service(tmp_path, {}, [])
    bundled = next(key for key, value in service.repository.load()["documents"].items() if not value.get("upload_id"))
    with pytest.raises(SourceManagerError) as caught:
        service.deactivate_source(bundled, user="owner", role=SourceManagerRole.SOURCE_MANAGER, reason="Outdated")
    assert caught.value.code == "DEACTIVATE_SOURCE_BUNDLED_CANONICAL"


def test_missing_remaining_chunks_fails_closed(tmp_path):
    service = _service(tmp_path, {"target": _managed("target", "unique")}, ["target"])
    before = deepcopy(service.repository.load()["source_manager"]["production_index"])
    with pytest.raises(SourceManagerError) as caught:
        service.deactivate_source("target", user="owner", role=SourceManagerRole.SOURCE_MANAGER, reason="Outdated")
    assert caught.value.code == "DEACTIVATE_SOURCE_ARTIFACTS_MISSING"
    registry = service.repository.load()
    assert registry["documents"]["target"]["activation_status"] == "Active"
    assert registry["source_manager"]["production_index"] == before


def test_cloud_artifact_chunks_rebuild_without_local_uploader_path(tmp_path):
    service = _service(tmp_path, {
        "target": _managed("target", "target"),
        "remaining": _managed("remaining", "remaining", chunks_path="C:/missing/windows/path"),
    }, ["target", "remaining"])
    service.repository.storage_backend.write_bytes(
        "sources/remaining/chunks/remaining.jsonl",
        (json.dumps({"chunk_id": "remaining:1", "document_id": "remaining", "text": "cloud regulation", "section": "One"}) + "\n").encode(),
        "application/x-ndjson",
    )
    result = service.deactivate_source("target", user="owner", role=SourceManagerRole.SOURCE_MANAGER, reason="Outdated")
    assert result["deactivation_mode"] == "retrieval_changing"


def test_publish_failure_restores_source_and_manifest_metadata(tmp_path, monkeypatch):
    remaining_chunks = _write_chunks(tmp_path, "remaining", "remaining searchable regulation")
    service = _service(tmp_path, {
        "target": _managed("target", "target"),
        "remaining": _managed("remaining", "remaining", chunks_path=remaining_chunks),
    }, ["target", "remaining"])
    before = deepcopy(service.repository.load()["source_manager"]["production_index"])
    monkeypatch.setattr(service.repository, "save", lambda _registry: (_ for _ in ()).throw(RuntimeError("publish failed")))
    with pytest.raises(SourceManagerError) as caught:
        service.deactivate_source("target", user="owner", role=SourceManagerRole.SOURCE_MANAGER, reason="Outdated")
    assert caught.value.code == "DEACTIVATE_SOURCE_MANIFEST_PUBLISH_FAILED"
    restored = service.repository.load()
    assert restored["documents"]["target"]["activation_status"] == "Active"
    assert restored["source_manager"]["production_index"] == before


def test_library_marks_duplicates_contributors_and_filters_inactive(tmp_path):
    service = _service(tmp_path, {
        "active": _managed("active", "same"),
        "inactive": _managed("inactive", "same", status="Inactive"),
    }, ["active"])
    active = service.library(include_inactive=False)
    assert "inactive" not in {item["document_id"] for item in active}
    row = next(item for item in active if item["document_id"] == "active")
    assert row["duplicate_content"] and row["retrieval_contributor"]
    assert "inactive" in {item["document_id"] for item in service.library(include_inactive=True)}


def test_ui_has_inactive_toggle_and_soft_delete_language():
    source = Path("src/ui/pages/source_manager.py").read_text(encoding="utf-8")
    assert 'st.toggle("Show inactive sources"' in source
    assert "Deactivate is a soft delete" in source
