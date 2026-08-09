from __future__ import annotations

from copy import deepcopy
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.document_resolver import load_registry
from src.schemas.source_manager import (
    CheckStatus, ManagedDocumentType, ManagedRegulatorySource, RelationshipType,
    SourceManagerRole, SourceStatus,
)
from src.source_manager.eligibility import production_eligible
from src.source_manager.errors import SourceManagerError, human_friendly_error
from src.source_manager.permissions import (
    SourceManagerAccessDenied, administrator_contact, auth_configuration_errors, auth_diagnostic,
    require_source_manager, resolve_current_user,
)
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService


def _repository(tmp_path):
    path = tmp_path / "data" / "zoning_registry.json"
    path.parent.mkdir(parents=True)
    path.write_text(Path("data/zoning_registry.json").read_text(encoding="utf-8"), encoding="utf-8")
    pdf_target = tmp_path / "storage" / "raw_pdfs" / "jackson_hill_redevelopment_plan.pdf"
    pdf_target.parent.mkdir(parents=True, exist_ok=True)
    import fitz
    document = fitz.open()
    for page_text in (
        "Jackson Hill Redevelopment Plan. Zone 1 permits residential uses.",
        "Maximum building height is 40 feet. Parking is one space per unit.",
    ):
        page = document.new_page()
        page.insert_text((72, 72), page_text)
    document.save(pdf_target)
    document.close()
    return SourceManagerRepository(path)


@pytest.fixture(autouse=True)
def authorized(monkeypatch):
    monkeypatch.setenv("NUIC_SOURCE_MANAGER_ENABLED", "true")
    monkeypatch.setenv("NUIC_AUTH_MODE", "local_bootstrap")
    monkeypatch.setenv("NUIC_LOCAL_SOURCE_MANAGER_USER", "source.manager@example.com")
    monkeypatch.setenv("NUIC_SOURCE_MANAGER_ALLOWED_USERS", "source.manager@example.com")


def _source(**changes):
    data = dict(
        document_id="managed_test", document_title="Managed Test Plan",
        document_type=ManagedDocumentType.REDEVELOPMENT_PLAN,
        authority="Jersey City Municipal Council", jurisdiction="Jersey City, New Jersey", effective_date=date(2025, 1, 1),
        applicable_redevelopment_areas=["jackson hill redevelopment plan"],
        uploaded_by="owner", stored_file_path="storage/raw_pdfs/jackson_hill_redevelopment_plan.pdf",
        file_hash="unique-hash",
    )
    data.update(changes)
    return ManagedRegulatorySource(**data)


def _draft(tmp_path, **changes):
    service = SourceManagerService(_repository(tmp_path))
    service.create_draft(_source(**changes))
    return service


def _set_record(service, **changes):
    registry = service.repository.load()
    registry["documents"]["managed_test"].update(changes)
    service.repository.save(registry)


def _complete_candidate_review(service):
    record = service.repository.load()["documents"]["managed_test"]
    for candidate in record.get("candidate_rules", []):
        service.review_candidate(
            "managed_test", candidate["candidate_id"], decision="confirmed", user="owner"
        )


def test_source_model_and_enum_validation():
    assert _source().activation_status is SourceStatus.DRAFT
    with pytest.raises(ValidationError):
        _source(document_type="not-a-type")


def test_valid_through_validation():
    with pytest.raises(ValidationError):
        _source(valid_through=date(2024, 1, 1))


def test_replacement_and_amendment_relationship_validation():
    with pytest.raises(ValidationError):
        _source(relationship_type=RelationshipType.REPLACEMENT)
    with pytest.raises(ValidationError):
        _source(document_type=ManagedDocumentType.AMENDMENT, relationship_type=RelationshipType.AMENDMENT)


def test_legacy_registry_compatibility(tmp_path):
    library = SourceManagerService(_repository(tmp_path)).library()
    assert any(item["document_id"] == "jersey_city_ldo" and item["used_by_agent"] for item in library)
    assert all("legacy_metadata_warning" in item for item in library)


def test_atomic_registry_write_and_backup(tmp_path):
    repository = _repository(tmp_path)
    registry = repository.load(); repository.save(registry); repository.save(registry)
    assert load_registry(repository.path)["documents"]
    assert list((repository.path.parent / "backups").glob("*.json"))
    assert not list(repository.path.parent.glob("*.tmp"))


def test_duplicate_file_hash_detection(tmp_path):
    service = _draft(tmp_path)
    existing = service.create_draft(_source(document_id="managed_other"))
    assert existing["document_id"] == "managed_test"


def test_duplicate_content_hash_detection(tmp_path):
    service = _draft(tmp_path, file_hash="one", content_hash="same")
    existing = service.create_draft(_source(document_id="managed_other", file_hash="two", content_hash="same"))
    assert existing["document_id"] == "managed_test"


def test_canonical_zone_overlay_rdp_binding(tmp_path):
    service = SourceManagerService(_repository(tmp_path))
    bindings = service.canonical_bindings()
    assert "r-1" in dict(bindings["zones"])
    assert "jackson hill redevelopment plan" in dict(bindings["redevelopment_areas"])
    with pytest.raises(SourceManagerError, match="not registered"):
        service.create_draft(_source(applicable_redevelopment_areas=["invented plan"]))


def test_source_status_transitions_and_illegal_transition(tmp_path):
    service = _draft(tmp_path)
    result = service.transition("managed_test", SourceStatus.PROCESSING, user="owner")
    assert result["activation_status"] == "Processing"
    with pytest.raises(SourceManagerError):
        service.transition("managed_test", SourceStatus.ACTIVE, user="owner")


def test_processing_to_ready_for_testing(tmp_path):
    service = _draft(tmp_path)
    result = service.process("managed_test", user="owner")
    assert result["activation_status"] == "Ready for Testing"
    assert result["page_count"] > 0


def test_processing_failure_isolated(tmp_path):
    service = _draft(tmp_path, stored_file_path="storage/missing.pdf")
    before = deepcopy(service.repository.load().get("source_manager", {}).get("production_index"))
    result = service.process("managed_test", user="owner")
    assert result["activation_status"] == "Failed"
    assert service.repository.load()["source_manager"]["production_index"] == before


def test_review_to_ready_requires_metadata(tmp_path):
    service = _draft(tmp_path)
    service.process("managed_test", user="owner")
    _complete_candidate_review(service)
    result = service.mark_ready_for_testing("managed_test", user="owner")
    assert result["activation_status"] == "Ready for Testing"
    assert result["review_status"] == "passed"


def test_authority_effective_and_applicability_validation(tmp_path):
    service = _draft(tmp_path)
    service.process("managed_test", user="owner")
    _set_record(service, authority=None)
    with pytest.raises(SourceManagerError, match="authority"):
        service.mark_ready_for_testing("managed_test", user="owner")


def test_validate_and_test_index_do_not_change_production(tmp_path):
    service = _draft(tmp_path); service.process("managed_test", user="owner"); _complete_candidate_review(service); service.mark_ready_for_testing("managed_test", user="owner")
    before = deepcopy(service.repository.load()["source_manager"]["production_index"])
    assert service.validate_source("managed_test", user="owner")
    assert service.build_test_index("managed_test", user="owner").startswith("test-")
    assert service.repository.load()["source_manager"]["production_index"] == before


def test_activation_guard_and_golden_failure(tmp_path):
    service = _draft(tmp_path); service.process("managed_test", user="owner"); _complete_candidate_review(service); service.mark_ready_for_testing("managed_test", user="owner")
    service.validate_source("managed_test", user="owner"); service.build_test_index("managed_test", user="owner")
    service.record_source_tests("managed_test", passed=True, golden_cases_passed=False, user="owner")
    with pytest.raises(SourceManagerError, match="failed testing"):
        service.activate("managed_test", user="owner", confirmed=True)


def test_ready_to_active_and_production_eligibility(tmp_path):
    service = _draft(tmp_path); service.process("managed_test", user="owner"); _complete_candidate_review(service); service.mark_ready_for_testing("managed_test", user="owner")
    service.validate_source("managed_test", user="owner"); service.build_test_index("managed_test", user="owner")
    service.record_source_tests("managed_test", passed=True, golden_cases_passed=True, user="owner")
    active = service.activate("managed_test", user="owner", confirmed=True)
    registry = service.repository.load()
    assert active["activation_status"] == "Active"
    assert production_eligible(registry["documents"]["managed_test"], registry)


@pytest.mark.parametrize("status", [SourceStatus.DRAFT, SourceStatus.FAILED, SourceStatus.INACTIVE, SourceStatus.SUPERSEDED])
def test_nonactive_sources_excluded(tmp_path, status):
    registry = _repository(tmp_path).load()
    record = _source().model_dump(mode="json") | {"activation_status": status.value}
    assert not production_eligible(record, registry)


def test_deactivation_requires_reason_and_excludes(tmp_path):
    service = _draft(tmp_path)
    _set_record(service, activation_status="Active", status="active", review_status="passed", validation_status="passed", test_status="passed", golden_case_status="passed", test_index_status="passed")
    with pytest.raises(SourceManagerError, match="reason"):
        service.transition("managed_test", SourceStatus.INACTIVE, user="owner")
    result = service.transition("managed_test", SourceStatus.INACTIVE, user="owner", reason="Outdated")
    assert result["deactivation_reason"] == "Outdated"


def test_restore_requires_confirmation(tmp_path):
    service = _draft(tmp_path); _set_record(service, activation_status="Inactive", status="inactive")
    with pytest.raises(SourceManagerError, match="Confirm"):
        service.restore("managed_test", user="owner", confirmed=False)
    assert service.restore("managed_test", user="owner", confirmed=True)["activation_status"] == "Active"


def test_audit_log_is_append_only(tmp_path):
    service = _draft(tmp_path)
    service.transition("managed_test", SourceStatus.PROCESSING, user="owner")
    actions = [item["action"] for item in service.audit_log()]
    assert actions == ["source_created", "status_changed"]


def test_audit_log_is_source_and_service_scoped(tmp_path):
    first = _draft(tmp_path)
    first.create_draft(_source(document_id="managed_other", file_hash="other-hash"))

    assert [event["document_id"] for event in first.audit_log()] == ["managed_other"]
    assert [
        event["action"] for event in first.audit_log(source_id="managed_test")
    ] == ["source_created"]

    second = SourceManagerService(first.repository)
    assert second.audit_log() == []
    assert len(second.list_all_audit_events()) >= 2


def test_role_authorization(monkeypatch):
    monkeypatch.setenv("NUIC_SOURCE_MANAGER_ENABLED", "false")
    with pytest.raises(SourceManagerAccessDenied):
        require_source_manager(SourceManagerRole.SOURCE_MANAGER)
    monkeypatch.setenv("NUIC_SOURCE_MANAGER_ENABLED", "true")
    with pytest.raises(SourceManagerAccessDenied):
        require_source_manager(SourceManagerRole.VIEWER)


def test_authorized_source_manager_identity():
    identity = resolve_current_user()
    assert identity.user_id == "source.manager@example.com"
    assert identity.role is SourceManagerRole.SOURCE_MANAGER
    require_source_manager(identity=identity)


def test_system_administrator_can_access(monkeypatch):
    monkeypatch.setenv("NUIC_SOURCE_MANAGER_ADMIN_USERS", "admin@example.com")
    monkeypatch.setenv("NUIC_LOCAL_SOURCE_MANAGER_USER", "admin@example.com")
    identity = resolve_current_user()
    assert identity.role is SourceManagerRole.SYSTEM_ADMINISTRATOR
    require_source_manager(identity=identity)


def test_viewer_and_anonymous_are_denied(monkeypatch):
    monkeypatch.setenv("NUIC_LOCAL_SOURCE_MANAGER_USER", "viewer@example.com")
    with pytest.raises(SourceManagerAccessDenied):
        require_source_manager(identity=resolve_current_user())
    monkeypatch.delenv("NUIC_LOCAL_SOURCE_MANAGER_USER")
    identity = resolve_current_user()
    assert not identity.authenticated
    with pytest.raises(SourceManagerAccessDenied):
        require_source_manager(identity=identity)


def test_local_bootstrap_requires_explicit_configuration(monkeypatch):
    monkeypatch.delenv("NUIC_AUTH_MODE")
    identity = resolve_current_user()
    assert identity.role is SourceManagerRole.VIEWER
    with pytest.raises(SourceManagerAccessDenied):
        require_source_manager(identity=identity)


def test_explicit_local_bootstrap_resolves_cindy(monkeypatch):
    monkeypatch.delenv("NUIC_LOCAL_SOURCE_MANAGER_USER", raising=False)
    monkeypatch.delenv("NUIC_SOURCE_MANAGER_ALLOWED_USERS", raising=False)
    monkeypatch.delenv("NUIC_SOURCE_MANAGER_ADMIN_USERS", raising=False)
    monkeypatch.setenv("NUIC_SOURCE_MANAGER_ENABLED", "false")
    monkeypatch.setenv("NUIC_ENVIRONMENT", "development")
    monkeypatch.setenv("NUIC_AUTH_MODE", "local_bootstrap")
    monkeypatch.setenv("NUIC_LOCAL_SOURCE_MANAGER_ENABLED", "true")
    monkeypatch.setenv("NUIC_LOCAL_SOURCE_MANAGER_USER_ID", "local-cindy")
    monkeypatch.setenv("NUIC_LOCAL_SOURCE_MANAGER_NAME", "Cindy")
    monkeypatch.setenv("NUIC_LOCAL_SOURCE_MANAGER_ROLE", "source_manager")
    identity = resolve_current_user()
    assert identity.user_id == "local-cindy"
    assert identity.display_name == "Cindy"
    assert identity.role is SourceManagerRole.SOURCE_MANAGER
    assert identity.is_local_bootstrap is True
    require_source_manager(identity=identity)
    assert auth_diagnostic(identity)["Access Decision"] == "Allowed"


@pytest.mark.parametrize("environment", ["production", "staging"])
def test_local_bootstrap_fails_closed_outside_development_and_test(monkeypatch, environment):
    monkeypatch.setenv("NUIC_ENVIRONMENT", environment)
    monkeypatch.setenv("NUIC_LOCAL_SOURCE_MANAGER_ENABLED", "true")
    monkeypatch.setenv("NUIC_LOCAL_SOURCE_MANAGER_ROLE", "system_administrator")
    identity = resolve_current_user()
    assert identity.role is SourceManagerRole.VIEWER
    with pytest.raises(SourceManagerAccessDenied):
        require_source_manager(identity=identity)


def test_explicit_bootstrap_disabled_is_denied(monkeypatch):
    monkeypatch.setenv("NUIC_ENVIRONMENT", "development")
    monkeypatch.setenv("NUIC_LOCAL_SOURCE_MANAGER_ENABLED", "false")
    monkeypatch.setenv("NUIC_SOURCE_MANAGER_ENABLED", "false")
    assert resolve_current_user().role is SourceManagerRole.VIEWER


def test_authenticated_allowlist_requires_trusted_provider_identity(monkeypatch):
    monkeypatch.setenv("NUIC_AUTH_MODE", "authenticated_allowlist")
    monkeypatch.setenv("NUIC_SOURCE_MANAGER_ALLOWED_EMAILS", "cindy@example.com")
    assert resolve_current_user().role is SourceManagerRole.VIEWER
    identity = resolve_current_user(
        authenticated_user_id="provider-123",
        authenticated_email="cindy@example.com",
        authenticated_display_name="Cindy",
    )
    assert identity.role is SourceManagerRole.SOURCE_MANAGER


def test_administrator_contact_configuration(monkeypatch):
    monkeypatch.setenv("NUIC_SOURCE_MANAGER_ADMIN_NAME", "Jane Admin")
    monkeypatch.setenv("NUIC_SOURCE_MANAGER_ADMIN_EMAIL", "jane@example.com")
    contact = administrator_contact()
    assert contact.name == "Jane Admin"
    assert contact.email == "jane@example.com"


def test_production_configuration_reports_bootstrap_and_missing_admin(monkeypatch):
    monkeypatch.setenv("NUIC_ENVIRONMENT", "production")
    monkeypatch.setenv("NUIC_AUTH_MODE", "local_bootstrap")
    monkeypatch.delenv("NUIC_SOURCE_MANAGER_ADMIN_EMAIL", raising=False)
    errors = auth_configuration_errors()
    assert "local_bootstrap is forbidden in production" in errors
    assert "NUIC_SOURCE_MANAGER_ADMIN_EMAIL is required in production" in errors


def test_browser_session_cannot_change_server_role(monkeypatch):
    monkeypatch.setenv("NUIC_LOCAL_SOURCE_MANAGER_USER", "viewer@example.com")
    fake_session_state = {"role": "System Administrator"}
    assert fake_session_state["role"] == "System Administrator"
    assert resolve_current_user().role is SourceManagerRole.VIEWER


def test_human_friendly_error_mapping_hides_exception_type():
    message, reference = human_friendly_error(KeyError("applicability"))
    assert "assigned" in message
    assert "KeyError" not in message and reference


def test_navigation_and_required_sections_are_separate():
    app = Path("streamlit_app.py").read_text(encoding="utf-8")
    page = Path("src/ui/pages/source_manager.py").read_text(encoding="utf-8")
    assert 'title="Property Analysis"' in app
    assert 'title="Source Manager"' in app
    assert "render_source_manager_page" in app
    assert 'default=True' in app
    assert "Validation Examples" not in app and "Choose an input" not in app
    for label in (
        "Source Library", "Add New Source", "Review Queue", "Verification & Testing",
        "Version History & Audit Log", "Upload PDF", "Add Website URL",
    ):
        assert label in page
    assert "st.stop()" not in page
    assert "Permanent Delete is not available" in page
    assert "Analyze a Property" not in page


def test_validation_examples_fixtures_preserved():
    assert Path("data/zoning_test_cases.json").is_file()
    assert Path("tests/golden_cases").is_dir()
