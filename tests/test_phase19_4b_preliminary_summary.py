from pathlib import Path

import streamlit_app as app
from src.calculations.development_scenario_calculator import (
    calculate_development_scenario,
)
from src.services.preliminary_envelope_summary_service import (
    build_preliminary_envelope_summary,
)
from tests.test_phase19_4a_geometry_scenarios import _assumed


def _scenario(plate=8000):
    return calculate_development_scenario(_assumed(plate))


def test_preliminary_envelope_prefers_phase19_result():
    summary = build_preliminary_envelope_summary(
        scenario_result=_scenario(),
        legacy_envelope={
            "maximum_footprint": {"value": 1, "status": "calculated"},
            "gross_envelope": {"value": 2, "status": "calculated"},
            "estimated_unit_capacity": {"value": 3, "status": "calculated"},
        },
    )
    assert summary.footprint_value_sqft == 8000
    assert summary.estimated_units == 51


def test_preliminary_envelope_uses_current_submitted_scenario():
    first = build_preliminary_envelope_summary(scenario_result=_scenario(8000))
    current = build_preliminary_envelope_summary(scenario_result=_scenario(7000))
    assert first.result_id != current.result_id
    assert current.footprint_value_sqft == 7000


def test_preliminary_envelope_updates_after_assumption_submit():
    first = build_preliminary_envelope_summary(scenario_result=_scenario(8000))
    second = build_preliminary_envelope_summary(scenario_result=_scenario(9000))
    assert first.estimated_units == 51
    assert second.estimated_units == 57


def test_preliminary_envelope_does_not_require_phase9_when_phase19_exists():
    summary = build_preliminary_envelope_summary(scenario_result=_scenario())
    assert summary.estimated_units == 51
    assert "Phase 9" not in str(summary.model_dump())


def test_preliminary_envelope_does_not_display_internal_phase_number():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    renderer = source[source.index("def render_preliminary_envelope_summary"):]
    assert "Phase 9" not in renderer


def test_assumption_based_footprint_is_not_labeled_verified_maximum():
    summary = build_preliminary_envelope_summary(scenario_result=_scenario())
    assert summary.footprint_status == "assumption_based_estimate"
    assert "User-assumed" in summary.footprint_basis


def test_preliminary_gfa_matches_scenario_result():
    scenario = _scenario()
    summary = build_preliminary_envelope_summary(scenario_result=scenario)
    assert summary.gross_floor_area_sqft == scenario.calculations["gross_floor_area"].raw_value


def test_preliminary_unit_count_matches_scenario_result():
    scenario = _scenario()
    summary = build_preliminary_envelope_summary(scenario_result=scenario)
    assert summary.estimated_units == scenario.calculations["estimated_units"].value


def test_address_change_clears_preliminary_envelope_summary(monkeypatch):
    state = {
        app.SCENARIO_RESULT_STATE_KEY: _scenario().model_dump(mode="json"),
        app.SCENARIO_PROPERTY_CONTEXT_KEY: "property-a",
    }
    monkeypatch.setattr(app.st, "session_state", state)
    app.clear_development_scenario_state()
    assert app.SCENARIO_RESULT_STATE_KEY not in state


def test_legacy_phase9_is_only_fallback():
    summary = build_preliminary_envelope_summary(
        scenario_result=None,
        legacy_envelope={
            "maximum_footprint": {
                "value": 4000, "status": "calculated", "explanation": "Legacy"
            },
            "gross_envelope": {
                "value": 20000, "status": "calculated", "explanation": "Legacy"
            },
            "estimated_unit_capacity": {
                "value": 20, "status": "calculated", "explanation": "Legacy"
            },
        },
    )
    assert summary.footprint_value_sqft == 4000
    assert summary.estimated_units == 20
    assert summary.result_id is None


def test_scenario_results_and_preliminary_envelope_share_same_result_id():
    scenario = _scenario()
    first = build_preliminary_envelope_summary(scenario_result=scenario)
    second = build_preliminary_envelope_summary(
        scenario_result=scenario.model_dump(mode="json")
    )
    assert first.result_id == second.result_id
