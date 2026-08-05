from __future__ import annotations

import json
import socket

import pytest

from scripts.report_property_calculation_acceptance import (
    CASES, _fixture, build_report, configure_runtime, write_report,
)
from src.current_property_state import (
    CALCULATION_INPUT_VERSION, CURRENT_PROPERTY_STATE_SCHEMA_VERSION,
    DEVELOPMENT_OPTIONS_VERSION, PROPERTY_REFRESH_NOTICE_KEY,
    VERIFIED_FACTS_VERSION, build_current_property_state,
    load_current_property_state,
)


def _state(case=CASES[0]):
    inputs = _fixture(case)
    return build_current_property_state(case["address"], {
        "location": {"matched_address": case["address"]},
        "parcel": {"lot_area_sqft": case["area"], "lot_width_ft": case["width"], "lot_depth_ft": case["depth"]},
        "base_zoning": {"zone": case["zoning"]},
        "applicable_documents": [{"document_id": case["document_id"]}],
        "development_analysis": {
            "property_summary": {"normalized_address": case["address"]},
            "scenario_inputs": inputs.model_dump(mode="json"),
            "development_options": {"selected_option_id": "maximum_by_right", "stale": True},
            "approval_path": {"project_path_type": "By-right zoning review"},
            "sources": [{"document_id": case["document_id"], "source_id": case["document_id"]}],
        },
    })


def test_old_state_refreshes_all_derived_outputs_once():
    state = _state()
    payload = state.model_dump(mode="json")
    payload.update({
        "state_schema_version": 1, "calculation_input_version": 1,
        "development_options_version": 1, "verified_facts_version": 1,
        "verified_property_facts": [{"label": "stale"}],
    })
    payload["development_analysis"]["development_options"] = {"selected_option_id": "maximum_by_right", "stale": True}
    session = {"current_property_state": payload}
    refreshed = load_current_property_state(session)
    assert refreshed.state_schema_version == CURRENT_PROPERTY_STATE_SCHEMA_VERSION
    assert refreshed.calculation_input_version == CALCULATION_INPUT_VERSION
    assert refreshed.development_options_version == DEVELOPMENT_OPTIONS_VERSION
    assert refreshed.verified_facts_version == VERIFIED_FACTS_VERSION
    assert len(refreshed.verified_property_facts) == 9
    assert "stale" not in refreshed.development_analysis["development_options"]
    assert session[PROPERTY_REFRESH_NOTICE_KEY] == "refreshed"


def test_old_state_without_calculation_input_requires_reanalysis():
    state = _state().model_copy(update={"development_analysis": {"property_summary": {"normalized_address": CASES[0]["address"]}}})
    session = {"current_property_state": state.model_copy(update={"state_schema_version": 1}).model_dump(mode="json")}
    refreshed = load_current_property_state(session)
    assert refreshed.development_analysis is None
    assert not refreshed.verified_property_facts
    assert session[PROPERTY_REFRESH_NOTICE_KEY] == "reanalyze"


def test_input_hash_change_recalculates_and_address_change_invalidates():
    state = _state()
    payload = state.model_dump(mode="json")
    old_hash = state.calculation_input_hash
    payload["development_analysis"]["scenario_inputs"]["assumptions"]["average_unit_size_sqft"]["value"] = "900"
    session = {"current_property_state": payload}
    refreshed = load_current_property_state(session)
    assert refreshed.calculation_input_hash != old_hash
    wrong = refreshed.model_copy(update={"normalized_address": "another fixture"})
    invalid = load_current_property_state({"current_property_state": wrong.model_dump(mode="json")})
    assert invalid.development_analysis is None
    assert not invalid.verified_property_facts


def test_identical_inputs_produce_stable_release_hashes():
    first = _state()
    second = _state()
    assert first.calculation_input_hash == second.calculation_input_hash
    assert first.development_options_input_hash == second.development_options_input_hash
    assert first.verified_facts_input_hash == second.verified_facts_input_hash


def test_minimum_dimensions_never_replace_actual_dimensions():
    state = _state()
    payload = state.model_dump(mode="json")
    parcel = payload["development_analysis"]["scenario_inputs"]["parcel"]
    parcel["lot_width_ft"].update({"value": None, "status": "requires_review"})
    parcel["lot_depth_ft"].update({"value": None, "status": "requires_review"})
    payload["parcel_context"].update({"lot_width_ft": None, "lot_depth_ft": None})
    rules = payload["development_analysis"]["scenario_inputs"]["rules"]
    rules["minimum_lot_width_ft"] = {"value": "25", "units": "ft", "status": "verified", "origin": "regulatory_rule", "source_refs": [{"document_id": CASES[0]["document_id"]}]}
    rules["minimum_lot_depth_ft"] = {"value": "50", "units": "ft", "status": "verified", "origin": "regulatory_rule", "source_refs": [{"document_id": CASES[0]["document_id"]}]}
    refreshed = load_current_property_state({"current_property_state": payload})
    facts = {item["label"]: item for item in refreshed.verified_property_facts}
    assert facts["Lot width"]["display"] == "Not available from current parcel data"
    assert facts["Lot depth"]["display"] == "Not available from current parcel data"


def test_three_scope_acceptance_report_is_offline_and_field_complete(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: calls.append((a, k)) or (_ for _ in ()).throw(AssertionError("network attempted")))
    configure_runtime(allow_remote=False)
    rows = build_report()
    paths = write_report(rows, tmp_path)
    assert not calls
    assert {row["fixture_id"] for row in rows} == {case["fixture_id"] for case in CASES}
    assert len({tuple(row["applicable_document_ids"]) for row in rows}) == 3
    for row in rows:
        assert row["footprint_range"] and row["gfa_range"] and row["unit_range"]
        assert len(row["verified_derived_property_facts"]) == 9
    assert json.loads(paths[0].read_text(encoding="utf-8"))


def test_remote_acceptance_requires_double_opt_in(monkeypatch):
    monkeypatch.delenv("NUIC_ALLOW_REMOTE_ACCEPTANCE", raising=False)
    with pytest.raises(SystemExit, match="NUIC_ALLOW_REMOTE_ACCEPTANCE=1"):
        configure_runtime(allow_remote=True)


def test_test_environment_rejects_supabase_backend_before_network(monkeypatch):
    from src.storage_backend import StorageConfig, StorageConfigurationError, create_storage_backend

    monkeypatch.setenv("NUIC_ENVIRONMENT", "test")
    with pytest.raises(StorageConfigurationError, match="disabled in the test environment"):
        create_storage_backend(StorageConfig(
            mode="supabase", supabase_url="https://example.invalid",
            supabase_secret_key="not-a-secret", bucket="fixture",
        ))
