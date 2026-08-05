from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import shutil

import pymupdf

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import ManagedRegulatorySource, SourceManagerRole
from src.source_manager.errors import _redact
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService
from tests.test_storage_backend import MemorySupabase


def _pdf(text: str | None = None) -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page()
    if text:
        page.insert_text((72, 72), text)
    payload = pdf.tobytes()
    pdf.close()
    return payload


def _service(tmp_path, monkeypatch, backend=None):
    monkeypatch.setenv("SOURCE_MANAGER_ENABLED", "true")
    monkeypatch.setenv("SOURCE_MANAGER_PUBLIC_UPLOAD_ENABLED", "true")
    monkeypatch.setenv("SOURCE_MANAGER_AUTO_PROCESS", "true")
    monkeypatch.setenv("SOURCE_MANAGER_AUTO_TEST", "false")
    data = tmp_path / "data"
    data.mkdir(parents=True)
    shutil.copy2(DEFAULT_REGISTRY_PATH, data / "zoning_registry.json")
    return SourceManagerService(SourceManagerRepository(data / "zoning_registry.json", storage_backend=backend or MemorySupabase()))


def _draft(service, document_id, title, payload, user="brenly"):
    return service.create_draft_source(
        ManagedRegulatorySource(document_id=document_id, document_title=title, uploaded_by=user, uploader_session_id=user),
        filename="Zoning Map_20251119.pdf" if "map" in title.casefold() else "ordinance.pdf",
        data=payload,
        content_type="application/pdf",
        role=SourceManagerRole.VIEWER,
    )


def test_new_session_processes_from_persisted_original_after_local_file_is_unavailable(tmp_path, monkeypatch):
    backend = MemorySupabase()
    first = _service(tmp_path / "first", monkeypatch, backend)
    payload = _pdf("Zoning ordinance searchable height standard")
    draft = _draft(first, "persisted_ordinance", "Ordinance", payload)
    object_path = draft["storage_object_path"]
    assert object_path == "sources/persisted_ordinance/original/ordinance.pdf"
    assert backend.exists(object_path)
    assert len(backend.read_bytes(object_path)) > 0
    assert sha256(backend.read_bytes(object_path)).hexdigest() == sha256(payload).hexdigest()

    second = _service(tmp_path / "second", monkeypatch, backend)
    second.repository._merge_persisted_sources()
    restored = second.repository.load()["documents"]["persisted_ordinance"]
    assert not restored.get("local_path")
    result = second.process("persisted_ordinance", user="other-admin", role=SourceManagerRole.SOURCE_MANAGER)
    assert result["activation_status"] == "Ready for Testing"
    assert result["indexed_chunk_count"] > 0


def test_zoning_map_with_zero_text_is_ready_but_not_text_retrievable(tmp_path, monkeypatch):
    service = _service(tmp_path, monkeypatch)
    _draft(service, "zoning_map_test", "Zoning Map 1", _pdf())
    result = service.run_automatic_pipeline("zoning_map_test", user="brenly", role=SourceManagerRole.VIEWER)
    assert result["activation_status"] == "Ready for Testing"
    assert result["processing_status"] == "processed_ready_for_testing"
    assert result["document_type"] == "zoning_map"
    assert result["text_retrieval_available"] is False
    assert result["indexed_chunk_count"] == 0
    assert result["processing_result"]["chunks_path"] is None
    assert service.search_activated_source("zoning_map_test", "zoning") == []


def test_scanned_ordinance_without_ocr_enters_needs_review(tmp_path, monkeypatch):
    monkeypatch.setenv("OCR_PROVIDER", "disabled")
    service = _service(tmp_path, monkeypatch)
    _draft(service, "scanned_ordinance", "Ordinance 12", _pdf())
    result = service.process("scanned_ordinance", user="brenly", role=SourceManagerRole.VIEWER)
    assert result["activation_status"] == "Needs Review"
    assert result["processing_result"]["error_code"] == "IMAGE_OR_SCANNED_PDF"
    assert result["processing_result"]["retryable"] is True
    assert "OCR or manual review" in result["processing_result"]["error"]


def test_failed_draft_retry_is_idempotent_and_preserves_error_history(tmp_path, monkeypatch):
    service = _service(tmp_path, monkeypatch)
    _draft(service, "retry_source", "Ordinance", _pdf("Regulatory setback standard"))
    import src.pdf_ingestion as ingestion
    original = ingestion.extract_pdf
    monkeypatch.setattr(ingestion, "extract_pdf", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("parser failed")))
    failed = service.process("retry_source", user="brenly", role=SourceManagerRole.VIEWER)
    assert failed["activation_status"] == "Failed"
    first_reference = failed["processing_result"]["error_reference"]
    monkeypatch.setattr(ingestion, "extract_pdf", original)
    retried = service.process("retry_source", user="new-admin", role=SourceManagerRole.SOURCE_MANAGER)
    assert retried["document_id"] == "retry_source"
    assert retried["activation_status"] == "Ready for Testing"
    assert retried["processing_error_history"][0]["error_reference"] == first_reference
    assert list(service.repository.load()["documents"]).count("retry_source") == 1


def test_error_log_redaction_covers_credentials():
    value = _redact("password=hunter2 token=abc123456 database_url=postgres://user:secret@host/db eyJabcdefghij.abcdefghijk")
    assert "hunter2" not in value and "abc123456" not in value and "secret@" not in value
