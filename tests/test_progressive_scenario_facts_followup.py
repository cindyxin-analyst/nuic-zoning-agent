from pathlib import Path

import pytest

from src.conversation.intent import classify_follow_up_intent
from src.conversation.service import _follow_up_topic
from src.current_property_state import build_current_property_state, conversation_projection
from src.verified_derived_facts import FACT_LABELS, build_verified_derived_property_facts
from tests.test_inline_property_conversation_hotfix import analysis as conversation_analysis


EXPECTED_SUGGESTIONS = (
    "How can I build more units here?",
    "Can I use the Affordable Housing Overlay?",
    "Would I have to go to the Planning Board?",
    "What if I include affordable units?",
    "How much parking would be required?",
)


def _state():
    payload = conversation_analysis()
    payload["property_summary"].update({"lot_width_ft": None, "lot_depth_ft": None})
    payload["development_standards"].extend([
        {"category": "minimum_lot_width", "value": 25, "unit": "ft", "display_status": "verified", "rule_verified": True},
        {"category": "front_setback", "value": None, "display_status": "verified_conditional", "finding": "Match adjacent building line", "rule_verified": True},
    ])
    return build_current_property_state("1 Main St", {
        "location": {"matched_address": "1 Main St"},
        "parcel": {"block": "1", "lot": "2", "lot_area_sqft": 5000},
        "base_zoning": {"zone": "R-1", "name": "Neighborhood Housing"},
        "redevelopment_plan": {"plan": None},
        "overlays": [],
        "development_analysis": payload,
    })


def test_verified_derived_projection_contains_exactly_nine_canonical_facts():
    facts = build_verified_derived_property_facts(_state())
    by_label = {item["label"]: item for item in facts}
    assert tuple(by_label) == FACT_LABELS
    assert by_label["Lot width"]["display"] == "Not available from current parcel data"
    assert by_label["Maximum stories"]["display"] == "3"
    assert by_label["Buildable footprint"]["display"] != "Not provided"
    assert by_label["Current GFA"]["display"] == "Not available from current official sources"


def test_projection_fails_closed_for_another_analysis_address():
    state = _state()
    state.development_analysis["property_summary"]["normalized_address"] = "Other Address"
    with pytest.raises(ValueError, match="PROPERTY_ANALYSIS_ADDRESS_MISMATCH"):
        build_verified_derived_property_facts(state)


def test_only_five_followup_suggestions_and_exact_routes():
    import streamlit_app

    assert streamlit_app.PROPERTY_FOLLOWUP_SUGGESTIONS == EXPECTED_SUGGESTIONS
    assert [_follow_up_topic(item) for item in EXPECTED_SUGGESTIONS] == [
        "development_capacity", "affordable_housing_overlay", "approval_path",
        "affordable_units_scenario", "parking_requirement",
    ]
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    assert "LOOKUP_FOLLOWUP_SUGGESTIONS" not in source
    assert "RULE_FOLLOWUP_SUGGESTIONS" not in source


@pytest.mark.parametrize("question", EXPECTED_SUGGESTIONS)
def test_five_followups_return_answer_or_partial_without_generic_failure(question):
    from src.conversation.service import PropertyConversationService
    from src.conversation.streamlit_adapter import ensure_property_conversation_state

    state = ensure_property_conversation_state(conversation_analysis(), {})
    _, response = PropertyConversationService.handle_follow_up(state, question)
    assert response.answer
    assert response.response_status in {"Answered", "Partially Answered"}
    assert "The follow-up could not be completed" not in response.answer


@pytest.mark.parametrize(("question", "field", "value"), [
    ("What if average unit size is 750 sq ft?", "average_unit_size_sqft", "750"),
    ("What if 20% of units are affordable?", "affordable_unit_pct", "0.2"),
    ("What if parking is 0.5 spaces per unit?", "parking_spaces_per_unit", "0.5"),
])
def test_free_text_assumption_changes_are_deterministic(question, field, value):
    intent = classify_follow_up_intent(question)
    assert intent.intent_type == "Change Assumption"
    assert str(intent.requested_changes[field]) == value


def test_scenario_input_change_invalidates_old_options_and_recalculates():
    from tests.test_phase19_1_regulatory_propagation import _build

    analysis = _build().model_dump(mode="json")
    address = analysis["property_summary"]["normalized_address"]
    state = build_current_property_state(address, {
        "location": {"matched_address": address},
        "parcel": {"lot_area_sqft": 5000},
        "base_zoning": {"zone": "R-1"},
        "development_analysis": analysis,
    })
    first = conversation_projection(state)["development_options"]
    efficiency = state.development_analysis["scenario_inputs"]["assumptions"]["planning_efficiency_pct"]
    efficiency.update({"value": "70", "status": "user_assumption", "origin": "user_assumption"})
    second = conversation_projection(state)["development_options"]
    assert first["scenario_input_hash"] != second["scenario_input_hash"]
    assert first != second


def test_official_parcel_dimension_source_enters_canonical_calculation_input():
    from src.schemas.property import ParcelDimensionResult, ParcelDimensionSource, PropertyRecord
    from src.services.development_scenario_service import build_development_scenario_inputs
    from tests.test_development_scenario_service import assumptions

    record = PropertyRecord(
        normalized_address="Fixture property",
        lot_area_sqft=5000,
        lot_width_ft=50,
        lot_depth_ft=100,
        parcel_geometry={"type": "Polygon", "coordinates": []},
        parcel_dimensions=ParcelDimensionResult(
            lot_width_ft=50,
            lot_depth_ft=100,
            source=ParcelDimensionSource.OFFICIAL_RECORDED,
            confidence="high",
        ),
        source_name="official fixture",
    )
    inputs = build_development_scenario_inputs(
        property_record=record,
        verified_fields=["lot_area_sqft"],
        verified_assertions=[],
        applicable_document_ids=[],
        assumptions=assumptions(),
    )
    assert inputs.parcel.lot_width_ft.status.value == "verified"
    assert inputs.parcel.lot_depth_ft.status.value == "verified"
    assert inputs.parcel.parcel_geometry == record.parcel_geometry
    diagnostics = {item["normalized_field_name"]: item for item in inputs.field_diagnostics}
    assert diagnostics["parcel_area_sqft"]["source_field_name"] == "lot_area_sqft"
    assert diagnostics["lot_width_ft"]["verification_status"] == "verified"
    assert "current_building_gfa_sqft" in inputs.missing_inputs


def test_property_record_aliases_normalize_once_before_calculation():
    from src.schemas.property import PropertyRecord

    record = PropertyRecord.model_validate({
        "normalized_address": "Fixture property",
        "parcel_area_sqft": 4000,
        "actual_lot_width": 40,
        "parcel_depth": 100,
        "geometry": {"type": "Polygon", "coordinates": []},
        "gross_floor_area_sqft": 2200,
        "source_name": "official fixture",
    })
    assert record.lot_area_sqft == 4000
    assert record.lot_width_ft == 40
    assert record.lot_depth_ft == 100
    assert record.current_building_gfa_sqft == 2200
    assert record.parcel_geometry["type"] == "Polygon"
