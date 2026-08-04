from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import shutil

import pytest

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import ManagedDocumentType, ManagedRegulatorySource
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setenv("NUIC_SOURCE_MANAGER_ENABLED", "true")
    data = tmp_path / "data"
    data.mkdir()
    shutil.copy2(DEFAULT_REGISTRY_PATH, data / "zoning_registry.json")
    return SourceManagerService(SourceManagerRepository(data / "zoning_registry.json"))


def source(**changes):
    values = {"document_id": "minimal_draft", "document_title": "Minimal Draft", "document_type": ManagedDocumentType.UNCLASSIFIED,
              "stored_file_path": "storage/source_manager/staging/minimal_draft/minimal.pdf", "uploaded_by": "admin",
              "file_hash": "abc123", "content_hash": "abc123"}
    values.update(changes)
    return ManagedRegulatorySource(**values)


def test_draft_created_with_all_optional_metadata_missing(service):
    before = deepcopy(service.repository.load()["source_manager"]["production_index"])
    record = service.create_draft(source())
    assert record["activation_status"] == "Draft"
    assert record["metadata_completeness_status"] in {"Incomplete", "Partially Complete"}
    assert {"authority", "jurisdiction", "effective_date", "applicability"} <= set(record["missing_metadata_fields"])
    assert service.repository.load()["source_manager"]["production_index"] == before
    assert not record["available_to_agent"]


def test_draft_file_saved_to_staging_with_relative_path(service):
    import pymupdf
    pdf = pymupdf.open(); pdf.new_page().insert_text((72, 72), "safe source")
    payload = pdf.tobytes(); pdf.close()
    relative, digest = service.save_uploaded_pdf("file_draft", "safe.pdf", payload)
    assert relative == "storage/source_manager/staging/file_draft/safe.pdf"
    assert not Path(relative).is_absolute()
    root = service.repository.path.parent.parent
    assert (root / relative).is_file()
    assert (root / Path(relative).parent / "manifest.json").is_file()
    assert len(digest) == 64


@pytest.mark.parametrize(("filename", "payload"), [("unsafe.exe", b"%PDF-1.4"), ("double.pdf.exe", b"%PDF-1.4"), ("fake.pdf", b"MZ")])
def test_invalid_file_rejected(service, filename, payload):
    with pytest.raises(Exception):
        service.save_uploaded_pdf("invalid", filename, payload)


def test_draft_creation_never_calls_openai(service, monkeypatch):
    monkeypatch.setattr("src.openai_runtime.create_configured_openai_client", lambda *a, **k: (_ for _ in ()).throw(AssertionError("OpenAI called")))
    assert service.create_draft(source())["activation_status"] == "Draft"


def test_url_draft_created_without_fetch(service, monkeypatch):
    monkeypatch.setattr(service, "fetch_website", lambda *a, **k: (_ for _ in ()).throw(AssertionError("fetch called")))
    fingerprint = service.create_url_draft_fingerprint("https://www.jerseycitynj.gov/resource")
    record = service.create_draft(source(document_id="url_draft", stored_file_path=None, source_url="https://www.jerseycitynj.gov/resource", file_hash=None, content_hash=fingerprint))
    assert record["activation_status"] == "Draft"


def test_duplicate_draft_idempotent(service):
    first = service.create_draft(source())
    second = service.create_draft(source(document_id="other_draft"))
    assert second["document_id"] == first["document_id"]


def test_metadata_patch_preserves_unspecified_fields_and_index(service):
    original = service.create_draft(source(notes="keep"))
    before = deepcopy(service.repository.load()["source_manager"]["production_index"])
    updated = service.update_draft_metadata(original["document_id"], {"authority": "City of Jersey City"}, user="admin")
    assert updated["notes"] == "keep"
    assert updated["authority"] == "City of Jersey City"
    assert service.repository.load()["source_manager"]["production_index"] == before


def test_activation_validation_rejects_incomplete_metadata(service):
    service.create_draft(source())
    from src.schemas.source_manager import SourceStatus
    service.transition("minimal_draft", SourceStatus.PROCESSING, user="admin")
    service.transition("minimal_draft", SourceStatus.NEEDS_REVIEW, user="admin")
    with pytest.raises(Exception, match="authority"):
        service.mark_ready_for_testing("minimal_draft", user="admin")
