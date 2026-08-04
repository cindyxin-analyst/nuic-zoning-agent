from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import shutil

import pymupdf
import pytest
from streamlit.testing.v1 import AppTest

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import ManagedRegulatorySource, SourceManagerRole
from src.source_manager.errors import SourceManagerError
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService


@pytest.fixture
def public_service(tmp_path, monkeypatch):
    monkeypatch.setenv("SOURCE_MANAGER_ENABLED", "true")
    monkeypatch.setenv("SOURCE_MANAGER_PUBLIC_UPLOAD_ENABLED", "true")
    monkeypatch.setenv("SOURCE_MANAGER_MAX_PENDING_SOURCES_PER_SESSION", "20")
    data = tmp_path / "data"; data.mkdir()
    shutil.copy2(DEFAULT_REGISTRY_PATH, data / "zoning_registry.json")
    return SourceManagerService(SourceManagerRepository(data / "zoning_registry.json"))


def _pdf_bytes(text="Public supplemental zoning source"):
    pdf = pymupdf.open(); pdf.new_page().insert_text((72, 72), text)
    payload = pdf.tobytes(); pdf.close(); return payload


def _draft(service, session="session-a", **changes):
    path, digest = service.save_uploaded_pdf(changes.pop("document_id", "public_draft"), "Public Source.pdf", _pdf_bytes())
    document_id = Path(path).parent.name
    values = {"document_id": document_id, "document_title": None, "document_type": None, "stored_file_path": path,
              "uploaded_by": session, "uploader_session_id": session, "file_hash": digest, "content_hash": digest}
    values.update(changes)
    return service.create_draft(ManagedRegulatorySource(**values), role=SourceManagerRole.VIEWER)


def test_source_manager_visible_without_login(monkeypatch):
    monkeypatch.setenv("NUIC_AUTH_MODE", "disabled")
    app = AppTest.from_string("from src.ui.pages.source_manager import render_source_manager_page\nrender_source_manager_page()", default_timeout=30).run()
    assert not app.exception
    assert any(tab.label == "Add New Source" for tab in app.tabs)
    assert not any("Request Access" in item.value for item in app.markdown)
    assert not any(button.label in {"Deactivate", "Restore Previous Version"} for button in app.button)


def test_upload_does_not_require_admin_or_token(public_service):
    record = _draft(public_service)
    assert record["activation_status"] == "Draft"
    assert record["uploader_session_id"] == "session-a"


def test_session_cannot_modify_other_draft(public_service):
    record = _draft(public_service)
    with pytest.raises(SourceManagerError, match="another browser session"):
        public_service.update_draft_metadata(record["document_id"], {"notes": "x"}, user="session-b", role=SourceManagerRole.VIEWER)


def test_file_upload_with_no_metadata_succeeds(public_service):
    before = deepcopy(public_service.repository.load()["source_manager"]["production_index"])
    record = _draft(public_service)
    assert record["document_type"] == "unclassified"
    assert record["authority"] is None and record["jurisdiction"] is None and record["effective_date"] is None
    assert record["missing_metadata_fields"]
    assert public_service.repository.load()["source_manager"]["production_index"] == before


def test_partial_metadata_succeeds(public_service):
    record = _draft(public_service, document_id="partial_draft", authority="City of Jersey City")
    assert record["metadata_completeness_status"] == "Partially Complete"


def test_url_upload_with_no_metadata_succeeds(public_service):
    fingerprint = public_service.create_url_draft_fingerprint("https://www.jerseycitynj.gov/example")
    model = ManagedRegulatorySource(document_id="url_public", source_url="https://www.jerseycitynj.gov/example", uploaded_by="session-a", uploader_session_id="session-a", content_hash=fingerprint)
    assert public_service.create_draft(model, role=SourceManagerRole.VIEWER)["activation_status"] == "Draft"


@pytest.mark.parametrize(("name", "payload", "code"), [("bad.exe", b"MZ", "FILE_TYPE_NOT_ALLOWED"), ("bad.pdf", b"MZ", "FILE_SIGNATURE_INVALID"), ("empty.txt", b"", "FILE_EMPTY")])
def test_public_upload_file_security(public_service, name, payload, code):
    with pytest.raises(SourceManagerError) as caught:
        public_service.save_uploaded_file("bad", name, payload)
    assert caught.value.code == code


def test_public_upload_path_traversal_rejected(public_service):
    with pytest.raises(SourceManagerError):
        public_service.save_uploaded_file("bad", "../escape.pdf", _pdf_bytes())


def test_public_upload_ssrf_rejected(public_service):
    with pytest.raises(Exception):
        public_service.create_url_draft_fingerprint("http://127.0.0.1/admin")


def test_public_upload_rate_limit(public_service, monkeypatch):
    monkeypatch.setenv("SOURCE_MANAGER_MAX_UPLOADS_PER_SESSION_PER_HOUR", "1")
    _draft(public_service)
    with pytest.raises(SourceManagerError) as caught:
        _draft(public_service, document_id="second_draft")
    assert caught.value.code == "UPLOAD_RATE_LIMITED"


def test_streamlit_uploaded_object_not_persisted(public_service):
    record = _draft(public_service)
    serialized = public_service.repository.load()["documents"][record["document_id"]]
    assert isinstance(serialized["local_path"], str)
    assert "UploadedFile" not in repr(serialized)
