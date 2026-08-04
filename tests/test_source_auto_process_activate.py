from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import shutil

import pymupdf
import pytest

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import ManagedRegulatorySource, SourceManagerRole
from src.source_manager.eligibility import production_eligible
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    for name in ("SOURCE_MANAGER_PUBLIC_UPLOAD_ENABLED", "SOURCE_MANAGER_AUTO_PROCESS", "SOURCE_MANAGER_AUTO_TEST", "SOURCE_MANAGER_AUTO_ACTIVATE_ON_PASS"):
        monkeypatch.setenv(name, "true")
    data = tmp_path / "data"; data.mkdir(); shutil.copy2(DEFAULT_REGISTRY_PATH, data / "zoning_registry.json")
    service = SourceManagerService(SourceManagerRepository(data / "zoning_registry.json"))
    pdf = pymupdf.open(); pdf.new_page().insert_text((72, 72), "Public zoning supplement. Maximum height candidate is forty feet.")
    payload = pdf.tobytes(); pdf.close()
    path, digest = service.save_uploaded_pdf("auto_source", "auto.pdf", payload)
    record = service.create_draft(ManagedRegulatorySource(document_id="auto_source", stored_file_path=path, uploaded_by="session-a", uploader_session_id="session-a", file_hash=digest, content_hash=digest), role=SourceManagerRole.VIEWER)
    return service, record


def test_draft_created_before_processing(candidate):
    service, record = candidate
    assert record["activation_status"] == "Draft"
    assert service.repository.load()["documents"]["auto_source"]["ingestion_status"] == "not_started"


def test_draft_auto_processes_tests_and_activates(candidate):
    service, _ = candidate
    final = service.run_automatic_pipeline("auto_source", user="session-a", role=SourceManagerRole.VIEWER)
    assert final["activation_status"] == "Active"
    assert final["automated_test_status"] == "passed"
    assert final["activation_mode"] == "provisional_supplemental"
    assert final["authority_level"] == "Unverified Supplemental Source"
    assert final["available_to_agent"] is True
    assert (service.repository.path.parent.parent / final["processing_result"]["extracted_path"]).is_file()
    assert (service.repository.path.parent.parent / final["processing_result"]["chunks_path"]).is_dir()


def test_processing_and_testing_do_not_write_production(candidate):
    service, _ = candidate
    before = deepcopy(service.repository.load()["source_manager"]["production_index"])
    processed = service.process("auto_source", user="session-a", role=SourceManagerRole.VIEWER)
    assert processed["activation_status"] == "Ready for Testing"
    assert service.repository.load()["source_manager"]["production_index"] == before
    tested = service.test_candidate_source("auto_source", user="session-a", role=SourceManagerRole.VIEWER)
    assert tested["activation_eligible"]
    assert service.repository.load()["source_manager"]["production_index"] == before


def test_failed_processing_preserves_draft_and_index(candidate, monkeypatch):
    service, _ = candidate; before = deepcopy(service.repository.load()["source_manager"]["production_index"])
    monkeypatch.setattr("src.pdf_ingestion.extract_pdf", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("parser failed")))
    result = service.process("auto_source", user="session-a", role=SourceManagerRole.VIEWER)
    assert result["activation_status"] == "Failed"
    assert (service.repository.path.parent.parent / result["local_path"]).is_file()
    assert service.repository.load()["source_manager"]["production_index"] == before


def test_provisional_source_is_searchable_but_not_bound_as_official(candidate):
    service, _ = candidate
    final = service.run_automatic_pipeline("auto_source", user="session-a", role=SourceManagerRole.VIEWER)
    registry = service.repository.load()
    assert production_eligible(final, registry)
    assert "auto_source" in registry["source_manager"]["production_index"]["document_ids"]
    assert all(binding.get("primary_document_id") != "auto_source" for group in registry["bindings"].values() for binding in group.values())
    results = service.search_activated_source("auto_source", "maximum height")
    assert results and results[0]["document_id"] == "auto_source"


def test_no_human_review_or_admin_approval_required(candidate):
    service, _ = candidate
    final = service.run_automatic_pipeline("auto_source", user="session-a", role=SourceManagerRole.VIEWER)
    assert final.get("reviewed_by") is None
    assert final["activation_status"] == "Active"


def test_activation_failure_preserves_source_and_production_index(candidate, monkeypatch):
    service, _ = candidate
    service.process("auto_source", user="session-a", role=SourceManagerRole.VIEWER)
    service.test_candidate_source("auto_source", user="session-a", role=SourceManagerRole.VIEWER)
    before = deepcopy(service.repository.load()["source_manager"]["production_index"])
    monkeypatch.setattr(service.repository, "save", lambda *_: (_ for _ in ()).throw(OSError("commit failed")))
    with pytest.raises(Exception, match="Activation failed"):
        service.activate("auto_source", user="session-a", confirmed=True, role=SourceManagerRole.VIEWER, automated=True)
    unchanged = service.repository.load()
    assert unchanged["source_manager"]["production_index"] == before
    assert unchanged["documents"]["auto_source"]["activation_status"] == "Ready for Testing"


@pytest.mark.parametrize(("extension", "content_type", "payload"), [
    ("txt", "text/plain", b"Public supplemental zoning text with searchable setback guidance."),
    ("html", "text/html", b"<html><body>Public supplemental zoning height guidance.</body></html>"),
])
def test_text_sources_process_and_activate(candidate, extension, content_type, payload):
    service, _ = candidate
    document_id = f"auto_{extension}"
    path, digest = service.save_uploaded_file(document_id, f"source.{extension}", payload, content_type=content_type)
    service.create_draft(ManagedRegulatorySource(document_id=document_id, stored_file_path=path, uploaded_by="session-a", uploader_session_id="session-a", file_hash=digest, content_hash=digest), role=SourceManagerRole.VIEWER)
    final = service.run_automatic_pipeline(document_id, user="session-a", role=SourceManagerRole.VIEWER)
    assert final["activation_status"] == "Active"
    assert service.search_activated_source(document_id, "supplemental zoning")
