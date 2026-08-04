from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import shutil

import pymupdf
import pytest

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import ManagedRegulatorySource, SourceManagerRole
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService


@pytest.fixture
def service(tmp_path, monkeypatch):
    for setting in (
        "SOURCE_MANAGER_AUTO_PROCESS", "SOURCE_MANAGER_AUTO_TEST",
        "SOURCE_MANAGER_AUTO_ACTIVATE_ON_PASS", "SOURCE_MANAGER_ALLOW_INCOMPLETE_METADATA",
        "SOURCE_MANAGER_PROVISIONAL_ACTIVATION", "SOURCE_MANAGER_RUNTIME_AUTO_REFRESH",
    ):
        monkeypatch.setenv(setting, "true")
    data = tmp_path / "data"
    data.mkdir()
    shutil.copy2(DEFAULT_REGISTRY_PATH, data / "zoning_registry.json")
    return SourceManagerService(SourceManagerRepository(data / "zoning_registry.json"))


def pdf_bytes(text: str, *, title: str | None = None) -> bytes:
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), text)
    if title:
        pdf.set_metadata({"title": title})
    payload = pdf.tobytes()
    pdf.close()
    return payload


def model(document_id="uploaded_guide", title=None):
    return ManagedRegulatorySource(
        document_id=document_id, document_title=title, document_type=None,
        uploaded_by="session", uploader_session_id="session",
    )


def test_document_name_optional_and_falls_back_to_pdf_title(service):
    record = service.create_draft_source(
        model(), filename="opaque.pdf", data=pdf_bytes("First heading", title="Embedded Official Guide"),
        content_type="application/pdf", role=SourceManagerRole.VIEWER,
    )
    assert record["document_title"] == "Embedded Official Guide"
    assert record["document_type"] == "unclassified"
    assert record["classification_status"] == "Pending Processing"


def test_document_name_falls_back_to_filename(service):
    assert service._draft_title("safe_document.txt", b"body") == "safe document"


def test_missing_metadata_does_not_block_draft_or_write_production(service):
    before = deepcopy(service.repository.load()["source_manager"]["production_index"])
    record = service.create_draft_source(
        model(), filename="guide.pdf", data=pdf_bytes("Residential property guide"),
        content_type="application/pdf", role=SourceManagerRole.VIEWER,
    )
    assert record["activation_status"] == "Draft"
    assert {"authority", "jurisdiction", "effective_date", "applicability"} <= set(record["missing_metadata_fields"])
    assert service.repository.load()["source_manager"]["production_index"] == before


def test_guidance_not_misclassified_as_amendment():
    kind, confidence, origin = SourceManagerService.classify_document_content(
        "Residential Property", "What can I do with my home? Official planning guidance and frequently asked questions.",
    )
    assert kind == "official_planning_guidance"
    assert confidence > 0.5 and origin == "Content Extracted"


def test_amendment_requires_amending_language():
    assert SourceManagerService.classify_document_content("AHO information", "Residential development guidance")[0] != "redevelopment_plan_amendment"
    assert SourceManagerService.classify_document_content(
        "Amendment", "Ordinance No. 24-001 amending sections of the redevelopment plan."
    )[0] == "redevelopment_plan_amendment"


def test_incomplete_metadata_activates_provisional_and_is_searchable(service):
    service.create_draft_source(
        model(), filename="guide.pdf", data=pdf_bytes("Property guide searchable height information."),
        content_type="application/pdf", role=SourceManagerRole.VIEWER,
    )
    final = service.run_automatic_pipeline("uploaded_guide", user="session", role=SourceManagerRole.VIEWER)
    assert final["activation_status"] == "Active"
    assert final["activation_mode"] == "provisional_supplemental"
    assert final["available_to_agent"] is True
    assert service.search_activated_source("uploaded_guide", "searchable height")


def test_processing_failure_preserves_draft_file_and_production(service, monkeypatch):
    draft = service.create_draft_source(
        model(), filename="guide.pdf", data=pdf_bytes("Readable source"),
        content_type="application/pdf", role=SourceManagerRole.VIEWER,
    )
    before = deepcopy(service.repository.load()["source_manager"]["production_index"])
    monkeypatch.setattr("src.pdf_ingestion.extract_pdf", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("parser failed")))
    failed = service.process_source("uploaded_guide", user="session", role=SourceManagerRole.VIEWER)
    assert failed["activation_status"] == "Failed"
    assert (service.repository.path.parent.parent / Path(draft["local_path"])).is_file()
    assert service.repository.load()["source_manager"]["production_index"] == before
