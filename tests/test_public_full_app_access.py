from __future__ import annotations

from pathlib import Path
import shutil

import pymupdf
import pytest

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import ManagedRegulatorySource, SourceManagerRole
from src.source_manager.errors import SourceManagerError
from src.source_manager.permissions import SourceManagerIdentity, capability_names, resolve_current_user
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService


@pytest.fixture
def service(tmp_path, monkeypatch):
    for key in ("SOURCE_MANAGER_ENABLED", "SOURCE_MANAGER_PUBLIC_UPLOAD_ENABLED", "SOURCE_MANAGER_AUTO_PROCESS",
                "SOURCE_MANAGER_AUTO_TEST", "SOURCE_MANAGER_AUTO_ACTIVATE_ON_PASS"):
        monkeypatch.setenv(key, "true")
    data = tmp_path / "data"; data.mkdir()
    shutil.copy2(DEFAULT_REGISTRY_PATH, data / "zoning_registry.json")
    return SourceManagerService(SourceManagerRepository(data / "zoning_registry.json"))


def _pdf(text="Official zoning ordinance. Maximum building height is forty feet."):
    pdf = pymupdf.open(); pdf.new_page().insert_text((72, 72), text)
    payload = pdf.tobytes(); pdf.close(); return payload


def _submit(service, source_id="public_submission"):
    return service.create_draft_source(
        ManagedRegulatorySource(document_id=source_id, document_title="Official Zoning Ordinance",
                                uploaded_by="browser-session", uploader_session_id="browser-session"),
        filename="ordinance.pdf", data=_pdf(), content_type="application/pdf",
        role=SourceManagerRole.PUBLIC_CONTRIBUTOR,
    )


def test_public_contributor_capability_matrix_has_no_manual_production_control():
    identity = SourceManagerIdentity("session", "Public", SourceManagerRole.PUBLIC_CONTRIBUTOR, False, "disabled")
    capabilities = set(capability_names(identity))
    assert {"create_source_submission", "retry_owned_submission_by_token", "view_submission_status_by_token"} <= capabilities
    assert not capabilities & {"activate_source", "deactivate_source", "view_audit_history", "publish_validated_candidate"}


def test_browser_configuration_cannot_resolve_system_processor(monkeypatch):
    monkeypatch.setenv("NUIC_ENVIRONMENT", "production")
    monkeypatch.setenv("NUIC_APP_SURFACE", "public_full_app")
    monkeypatch.setenv("NUIC_TRUST_PRIVATE_APP_VIEWERS", "false")
    assert resolve_current_user().role is SourceManagerRole.VIEWER


def test_submission_token_is_returned_once_and_only_hash_is_persisted(service):
    result = _submit(service)
    token = result["submission_token"]
    assert len(token) >= 32 and "submission_token_hash" not in result
    record = service.repository.load()["documents"][result["document_id"]]
    assert record["submission_token_hash"] and record["submission_token_hash"] != token
    assert service.public_submission_status(result["document_id"], token)["activation_status"] == "Draft"
    with pytest.raises(SourceManagerError, match="token is invalid"):
        service.public_submission_status(result["document_id"], "wrong-token")


def test_public_contributor_cannot_manually_activate_or_deactivate(service):
    result = _submit(service)
    with pytest.raises(Exception):
        service.activate(result["document_id"], user="browser-session", confirmed=True,
                         role=SourceManagerRole.PUBLIC_CONTRIBUTOR)
    with pytest.raises(Exception):
        service.deactivate_source(result["document_id"], user="browser-session",
                                  role=SourceManagerRole.PUBLIC_CONTRIBUTOR, reason="test")


def test_system_processor_pipeline_activates_only_after_checks(service):
    result = _submit(service)
    final = service.run_public_submission_pipeline(result["document_id"])
    assert final["activation_status"] == "Active"
    assert final["available_to_agent"] is True
    assert final["automated_test_status"] == "passed"


def test_unclassified_public_submission_needs_review_and_pointer_is_unchanged(service):
    result = service.create_draft_source(
        ManagedRegulatorySource(document_id="unclassified_public", document_title="Uploaded Material",
                                uploaded_by="browser-session", uploader_session_id="browser-session"),
        filename="material.pdf", data=_pdf("Some material without regulatory classification."), content_type="application/pdf",
        role=SourceManagerRole.PUBLIC_CONTRIBUTOR,
    )
    before = service.repository.load()["source_manager"]["production_index"].copy()
    final = service.run_public_submission_pipeline(result["document_id"])
    assert final["activation_status"] == "Needs Review"
    assert final["available_to_agent"] is False
    assert service.repository.load()["source_manager"]["production_index"] == before


def test_public_file_submission_rejects_non_pdf(service):
    with pytest.raises(SourceManagerError, match="must be PDF"):
        service.create_draft_source(
            ManagedRegulatorySource(document_id="public_text", document_title="Text", uploaded_by="session"),
            filename="source.txt", data=b"zoning", content_type="text/plain",
            role=SourceManagerRole.PUBLIC_CONTRIBUTOR,
        )


def test_public_app_contains_one_link_and_no_private_repository_surface():
    public_app = Path("streamlit_app.py").read_text(encoding="utf-8")
    page = Path("src/ui/pages/source_manager.py").read_text(encoding="utf-8")
    assert 'title="Property Analysis"' in public_app
    assert 'title="Source Manager"' in public_app
    assert "github.com" not in page.casefold() and "service-role" not in page.casefold()
