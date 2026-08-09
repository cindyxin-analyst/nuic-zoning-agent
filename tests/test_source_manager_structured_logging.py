from __future__ import annotations

import logging
from pathlib import Path
import shutil

import pytest
import pymupdf

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import ManagedRegulatorySource, SourceManagerRole
from src.source_manager.errors import log_source_manager_exception
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setenv("SOURCE_MANAGER_ENABLED", "true")
    monkeypatch.setenv("SOURCE_MANAGER_PUBLIC_UPLOAD_ENABLED", "true")
    monkeypatch.setattr("src.source_manager.service.validate_remote_url", lambda value: value)
    data = tmp_path / "data"
    data.mkdir()
    shutil.copy2(DEFAULT_REGISTRY_PATH, data / "zoning_registry.json")
    return SourceManagerService(SourceManagerRepository(data / "zoning_registry.json"))


def _url_draft(service, url="https://user:credential@www.nj.gov/path/map.pdf?token=secret-query"):
    return service.create_draft_source(
        ManagedRegulatorySource(document_id="jersey_city_zoning_map_1cad88fd", document_title="Jersey City Zoning Map",
                                source_url=url, uploaded_by="brenly", uploader_session_id="brenly"),
        role=SourceManagerRole.VIEWER,
    )


def test_remote_fetch_exception_logs_reference_traceback_stage_and_preserves_draft(service, monkeypatch, caplog):
    _url_draft(service)
    before = service.repository.load()["source_manager"]["production_index"].copy()
    monkeypatch.setattr(service, "fetch_public_source_url", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("TLS failed password=hunter2")))
    with caplog.at_level(logging.INFO, logger="nuic.source_manager"):
        result = service.process("jersey_city_zoning_map_1cad88fd", user="brenly", role=SourceManagerRole.VIEWER)
    reference = result["processing_result"]["error_reference"]
    logged = caplog.text
    assert reference in logged
    assert "operation=process_url_source" in logged
    assert "processing_stage=remote_fetch" in logged
    assert "draft_id=jersey_city_zoning_map_1cad88fd" in logged
    assert "exception_type=RuntimeError" in logged
    assert "Traceback (most recent call last)" in logged and "service.py" in logged
    assert "hunter2" not in logged
    assert "credential" not in logged and "secret-query" not in logged and "token=" not in logged
    assert "source_host=www.nj.gov" in logged and "source_path_sha256=" in logged
    assert service.repository.load()["documents"][result["document_id"]]
    assert service.repository.load()["source_manager"]["production_index"] == before
    assert not any("use_container_width" in record.getMessage() for record in caplog.records if record.name == "nuic.source_manager")


def test_public_automatic_processing_failure_has_a_persisted_reference(service, monkeypatch, caplog):
    draft = _url_draft(service)
    monkeypatch.setattr(
        service, "fetch_public_source_url",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("TLS failed")),
    )
    with caplog.at_level(logging.ERROR, logger="nuic.source_manager"):
        result = service.run_public_submission_pipeline(draft["document_id"])

    reference = result["processing_result"]["error_reference"]
    assert result["processing_status"] == "failed"
    assert reference and reference != "unavailable"
    assert "operation=automatic_source_processing" in caplog.text
    assert "processing_stage=remote_fetch" in caplog.text
    assert f"draft_id={draft['document_id']}" in caplog.text


def test_automatic_source_test_failure_is_logged_and_persisted(service, monkeypatch, caplog):
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), "Official zoning ordinance. Maximum height is forty feet.")
    draft = service.create_draft_source(
        ManagedRegulatorySource(
            document_id="automatic_test_failure", document_title="Official Zoning Ordinance",
            uploaded_by="browser-session", uploader_session_id="browser-session",
        ),
        filename="ordinance.pdf", data=pdf.tobytes(), content_type="application/pdf",
        role=SourceManagerRole.PUBLIC_CONTRIBUTOR,
    )
    pdf.close()
    processed = service.process(
        draft["document_id"], user="system-processor", role=SourceManagerRole.SYSTEM_PROCESSOR,
    )
    assert processed["activation_status"] == "Ready for Testing"
    monkeypatch.setattr(
        service, "build_test_index",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("test index write failed")),
    )

    with caplog.at_level(logging.ERROR, logger="nuic.source_manager"):
        result = service.test_candidate_source(
            draft["document_id"], user="system-processor", role=SourceManagerRole.SYSTEM_PROCESSOR,
        )

    reference = result["error_reference"]
    persisted = service.repository.load()["documents"][draft["document_id"]]
    assert reference and reference != "unavailable"
    assert persisted["processing_status"] == "failed"
    assert persisted["processing_result"]["error_reference"] == reference
    assert "operation=automatic_source_processing" in caplog.text
    assert "processing_stage=run_source_tests" in caplog.text


def test_structured_logger_uses_redacted_exception_with_exc_info(caplog):
    try:
        raise ValueError("Authorization: Bearer secret-token database_url=postgres://user:password@host/db")
    except ValueError as exc:
        with caplog.at_level(logging.ERROR, logger="nuic.source_manager"):
            log_source_manager_exception(error_reference="safe123", operation="retry_processing",
                processing_stage="remote_fetch", draft_id="draft", source_type="website_url",
                source_url="https://user:pass@example.com/file.pdf?api_key=secret", exception=exc)
    record = caplog.records[-1]
    assert record.exc_info is not None
    assert "safe123" in caplog.text and "ValueError" in caplog.text
    assert "secret-token" not in caplog.text and "password@" not in caplog.text and "api_key" not in caplog.text


def test_ui_safe_error_contains_reference_but_not_traceback_or_secret(monkeypatch, tmp_path):
    from src.ui.pages import source_manager as page
    shown = []
    # This UI assertion is independent of the deployment-specific diagnostic
    # sink; avoid asking Streamlit to resolve absent local secrets here.
    monkeypatch.setattr("src.source_manager.errors.operation_error_path", lambda: tmp_path / "operation-errors.jsonl")
    monkeypatch.setattr(page.st, "error", shown.append)
    result = page._safe(lambda: (_ for _ in ()).throw(RuntimeError("password=private-value")),
                        operation_type="process_url_source", stage="remote_fetch", source_id="draft")
    assert result is None and len(shown) == 1
    assert "Error reference:" in shown[0]
    assert "private-value" not in shown[0] and "Traceback" not in shown[0] and "RuntimeError" not in shown[0]


def test_cloud_hydration_log_has_safe_bucket_object_and_no_secret(caplog):
    try:
        raise RuntimeError("Authorization: Bearer cloud-secret")
    except RuntimeError as exc:
        with caplog.at_level(logging.ERROR, logger="nuic.source_manager"):
            log_source_manager_exception(
                error_reference="hydrate123", operation="hydrate_cloud_runtime",
                processing_stage="validate_runtime_objects", source_type="cloud_runtime",
                storage_bucket="nuic-agent-data",
                object_path="runtime/files/storage/source_manager/production_indexes/runtime-x/zoning_chunks.sqlite3",
                exception=exc,
            )
    assert "storage_bucket=nuic-agent-data" in caplog.text
    assert "object_path=runtime/files/storage/source_manager/production_indexes/runtime-x/zoning_chunks.sqlite3" in caplog.text
    assert "cloud-secret" not in caplog.text
