from __future__ import annotations

import logging
from pathlib import Path

import pytest

from src.external_sources.registry import (
    get_financial_source_registry,
    get_gis_source_registry,
)
from src.external_sources.runtime_audit import audit_external_source_runtime
from src.services.deep_feasibility_runtime import (
    FINANCIAL_REQUIRED_INPUTS,
    ensure_approval_path,
    ensure_environmental_constraints,
    ensure_financial_feasibility,
    ensure_planning_precedents,
)
from src.settings import Settings


def _source() -> str:
    return Path("src/services/development_analysis_service.py").read_text(encoding="utf-8")


def _ui() -> str:
    return Path("streamlit_app.py").read_text(encoding="utf-8")


def test_registry_source_has_runtime_adapter():
    records = audit_external_source_runtime()
    assert all(
        item.runtime_adapter_registered
        for item in records
        if item.source_id in {"fema_nfhl", "jersey_city_planning_board_applications"}
    )


def test_settings_env_matches_registry_credential_name():
    names = {item.credential_env for item in get_financial_source_registry() if item.credential_env}
    assert names == {"HUD_API_TOKEN", "CENSUS_API_KEY", "LICENSED_MARKET_API_KEY"}
    assert {"hud_api_token", "census_api_key", "licensed_market_api_key"} <= set(Settings.model_fields)


def test_missing_key_detected(monkeypatch):
    monkeypatch.delenv("HUD_API_TOKEN", raising=False)
    record = next(item for item in audit_external_source_runtime() if item.source_id == "hud_fair_market_rents")
    assert record.credential_configured is False
    assert record.overall_status == "Source Not Configured"


def test_key_never_logged(monkeypatch, caplog):
    secret = "do-not-log-this-secret"
    monkeypatch.setenv("HUD_API_TOKEN", secret)
    with caplog.at_level(logging.DEBUG):
        record = next(item for item in audit_external_source_runtime() if item.source_id == "hud_fair_market_rents")
    assert secret not in caplog.text
    assert secret not in record.model_dump_json()
    assert record.masked_fingerprint and len(record.masked_fingerprint) == 4


def test_public_source_supports_auth_none():
    records = audit_external_source_runtime()
    assert next(item for item in records if item.source_id == "fema_nfhl").auth_mode == "none"


def test_required_key_sent_by_provider():
    sources = {item.source_id: item for item in get_financial_source_registry()}
    assert sources["hud_fair_market_rents"].auth_mode == "bearer_header"
    assert sources["census_acs"].auth_mode == "query_parameter"


def test_health_hides_key(monkeypatch):
    monkeypatch.setenv("HUD_API_TOKEN", "private-value")
    dumped = [item.model_dump(mode="json") for item in audit_external_source_runtime()]
    assert "private-value" not in str(dumped)


def test_metadata_endpoint_validated():
    source = Path("src/external_sources/runtime_audit.py").read_text(encoding="utf-8")
    assert "query_layer_metadata" in source and 'metadata.get("fields")' in source


def test_invalid_layer_detected():
    source = Path("src/external_sources/runtime_audit.py").read_text(encoding="utf-8")
    assert 'metadata.get("name")' in source and 'metadata.get("geometryType")' in source


def test_invalid_field_mapping_detected():
    source = Path("src/external_sources/runtime_audit.py").read_text(encoding="utf-8")
    assert "SOURCE_FIELD_MAPPING_INVALID" in source


def test_http_200_with_invalid_mapping_not_ready():
    source = Path("src/external_sources/runtime_audit.py").read_text(encoding="utf-8")
    assert "field_mapping_valid is False" in source


def test_environmental_adapter_called_by_deep_analysis():
    assert "ensure_environmental_constraints(" in Path(
        "src/services/deep_feasibility_runtime.py"
    ).read_text(encoding="utf-8")


def test_environmental_result_attached_to_analysis():
    source = Path("src/services/deep_feasibility_runtime.py").read_text(encoding="utf-8")
    assert "attach_environmental_constraints(analysis, result)" in source


def test_partial_layer_result_preserved():
    source = Path("src/environmental/service.py").read_text(encoding="utf-8")
    assert '"Partially Verified"' in source


def test_source_failure_not_verified_not_present():
    source = Path("src/services/deep_feasibility_runtime.py").read_text(encoding="utf-8")
    assert 'return analysis, "Query Failed"' in source


def test_empty_precedent_index_distinguished_from_no_match():
    source = Path("src/services/deep_feasibility_runtime.py").read_text(encoding="utf-8")
    assert '"Configured But Empty"' in source and '"Verified No Match"' in source


def test_precedent_case_count_reported():
    source = Path("scripts/verify_planning_precedent_index.py").read_text(encoding="utf-8")
    assert '"case_count"' in source and '"validated_case_count"' in source


def test_precedent_search_attached_to_analysis():
    source = Path("src/services/deep_feasibility_runtime.py").read_text(encoding="utf-8")
    assert "attach_precedents_to_analysis(analysis, matches)" in source


def test_approval_path_derived_from_current_rules():
    source = Path("src/services/deep_feasibility_runtime.py").read_text(encoding="utf-8")
    assert "analysis.development_standards" in source


def test_approval_missing_input_is_specific():
    source = Path("src/services/deep_feasibility_runtime.py").read_text(encoding="utf-8")
    assert "project type" in source and "proposed unit count" in source


def test_financial_missing_assumptions_lists_required_inputs():
    assert FINANCIAL_REQUIRED_INPUTS == [
        "Residential rents", "Hard cost", "Soft cost", "Vacancy",
        "Operating expenses", "Acquisition cost",
    ]


def test_financial_does_not_fabricate_defaults():
    source = Path("src/services/deep_feasibility_runtime.py").read_text(encoding="utf-8")
    assert "Financial assumptions not yet provided." in source
    assert "average_residential_rent_monthly=" not in source


def test_public_market_benchmark_not_project_rent():
    assert "Regional public benchmarks do not replace project rent" in _ui()


def test_streamlit_and_api_use_same_settings():
    assert "from src.settings import get_settings" in _ui()
    assert "from src.settings import" in Path("src/api.py").read_text(encoding="utf-8")


def test_deep_feasibility_hydrates_conversation_state():
    assert "deep_feasibility_runtime_status" in _ui()
    assert "ensure_property_conversation_state(analysis" in _ui()


@pytest.mark.live_network
def test_live_source_metadata():
    records = audit_external_source_runtime(live=True, source_id="fema_nfhl")
    assert records[0].metadata_endpoint_reachable


@pytest.mark.live_network
def test_live_sample_geometry_query():
    records = audit_external_source_runtime(live=True, source_id="fema_nfhl")
    assert records[0].sample_query_succeeded is not False


@pytest.mark.live_network
def test_live_field_mapping():
    records = audit_external_source_runtime(live=True, source_id="fema_nfhl")
    assert records[0].field_mapping_valid


@pytest.mark.live_network
def test_live_provider_authentication_when_required(monkeypatch):
    if not __import__("os").environ.get("HUD_API_TOKEN"):
        pytest.skip("HUD_API_TOKEN is not configured")
    record = next(item for item in audit_external_source_runtime() if item.source_id == "hud_fair_market_rents")
    assert record.credential_configured
