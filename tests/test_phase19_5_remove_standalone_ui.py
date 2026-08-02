from pathlib import Path

from streamlit.testing.v1 import AppTest
from src.calculations.development_scenario_calculator import (
    calculate_development_scenario,
)
from src.evidence_guardrails import RetrievalScopeViolation, validate_retrieved_chunks
from src.schemas.development_scenario import (
    ScenarioCalculationStatus,
    ScenarioInputOrigin,
)
from src.services.development_scenario_service import calculate_option_scenario
from tests.test_phase19_4a_geometry_scenarios import _assumed


SOURCE = Path("streamlit_app.py").read_text(encoding="utf-8")
RENDER_ANALYSIS = SOURCE[
    SOURCE.index("def render_development_analysis"):
    SOURCE.index("\ndef _scenario_assumption")
]


def test_standalone_planning_assumptions_ui_is_removed():
    assert "render_development_scenario_calculator(analysis)" not in RENDER_ANALYSIS
    assert "Planning assumptions" not in RENDER_ANALYSIS
    assert "Recalculate scenario" not in RENDER_ANALYSIS


def test_standalone_scenario_results_list_is_removed():
    assert "SCENARIO_RESULT_DISPLAY_ORDER" not in RENDER_ANALYSIS
    assert "Scenario Results" not in RENDER_ANALYSIS


def test_rendered_analysis_has_no_standalone_scenario_controls():
    test_app = AppTest.from_string(
        """
import streamlit_app as app
from tests.test_phase19_1_regulatory_propagation import _build
app.render_development_analysis(_build().model_dump(mode="json"))
"""
    ).run(timeout=30)
    assert not test_app.exception
    assert not any(
        button.label == "Recalculate scenario" for button in test_app.button
    )
    visible = " ".join(item.value for item in test_app.markdown)
    assert "Planning assumptions" not in visible
    assert "Scenario Results" not in visible


def test_phase19_calculator_is_preserved():
    result = calculate_development_scenario(_assumed())
    assert result.calculations["estimated_units"].value == 51


def test_phase20_can_supply_option_specific_assumptions():
    scenarios = [_assumed(plate) for plate in (6000, 8000, 10000)]
    results = [
        calculate_option_scenario(
            verified_parcel_facts=item.parcel,
            verified_regulatory_rules=item.rules,
            assumptions=item.assumptions,
        )
        for item in scenarios
    ]
    assert [item.calculations["buildable_footprint"].value for item in results] == [
        6000, 8000, 10000
    ]
    assert [item.calculations["estimated_units"].value for item in results] == [
        38, 51, 64
    ]


def test_assumed_floor_plate_enables_calculation():
    result = calculate_option_scenario(
        verified_parcel_facts=_assumed().parcel,
        verified_regulatory_rules=_assumed().rules,
        assumptions=_assumed().assumptions,
    )
    assert result.calculations["gross_floor_area"].value == 48000


def test_assumed_floor_plate_is_not_reported_as_verified():
    result = calculate_development_scenario(_assumed())
    footprint = result.calculations["buildable_footprint"]
    assert footprint.status is ScenarioCalculationStatus.ASSUMPTION_BASED_ESTIMATE
    assert footprint.input_origins["planning_floor_plate"] is ScenarioInputOrigin.USER_ASSUMPTION


def test_assumption_based_option_cannot_be_by_right():
    footprint = calculate_development_scenario(_assumed()).calculations[
        "buildable_footprint"
    ]
    assert footprint.verification_needed
    assert any("not a verified by-right" in item for item in footprint.warnings)


def test_removing_ui_does_not_remove_calculator_service():
    service = Path("src/services/development_scenario_service.py").read_text(
        encoding="utf-8"
    )
    assert "def calculate_option_scenario(" in service
    assert "calculate_development_scenario(" in service


def test_regular_property_qa_is_unchanged():
    assert "def render_property_qa(" in SOURCE
    assert "answer_unified_property_question(" in SOURCE


def test_phase17_guardrails_remain_active():
    try:
        validate_retrieved_chunks(
            [{"document_id": "wrong", "chunk_id": "c"}],
            allowed_document_ids={"applicable"},
        )
    except RetrievalScopeViolation:
        pass
    else:
        raise AssertionError("Out-of-scope evidence was not rejected")
