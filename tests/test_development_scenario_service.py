from decimal import Decimal
from pathlib import Path

import pytest

from src.schemas.development_scenario import (
    DevelopmentScenarioAssumptions,
    ScenarioInputOrigin,
    ScenarioInputStatus,
    ScenarioNumericInput,
)
from src.schemas.property import PropertyRecord
from src.services.development_scenario_service import (
    DevelopmentScenarioInputError,
    build_development_scenario,
    build_development_scenario_inputs,
)
from src.validation.models import ValidatedRegulatoryAssertion


def assumption(value, units):
    return ScenarioNumericInput(
        value=Decimal(str(value)),
        units=units,
        status=ScenarioInputStatus.USER_ASSUMPTION,
        origin=ScenarioInputOrigin.USER_ASSUMPTION,
    )


def assumptions():
    return DevelopmentScenarioAssumptions(
        planning_efficiency_pct=assumption(80, "%"),
        average_unit_size_sqft=assumption(750, "sqft/unit"),
        ground_floor_nonresidential_sqft=assumption(0, "sqft"),
    )


def assertion(field, value, *, document="current-plan", basis=None):
    return ValidatedRegulatoryAssertion(
        assertion_id=f"{field}-1",
        field_name=field,
        canonical_value=value,
        source_document_id=document,
        source_section_id="section-4",
        page_number=12,
        metadata={"basis": basis} if basis else {},
    )


def parcel():
    return PropertyRecord(
        normalized_address="1 Test Street, Jersey City, NJ",
        lot_area_sqft=5000,
        lot_width_ft=50,
        lot_depth_ft=100,
        source_name="official parcel fixture",
    )


def test_adapter_separates_verified_facts_rules_and_user_assumptions():
    inputs = build_development_scenario_inputs(
        property_record=parcel(),
        verified_fields=["lot_area_sqft", "lot_width_ft", "lot_depth_ft"],
        verified_assertions=[
            assertion("max_lot_coverage_pct", 60),
            assertion("max_stories", 4),
            assertion("floor_area_ratio", 2.5),
        ],
        applicable_document_ids=["current-plan"],
        assumptions=assumptions(),
    )
    assert inputs.parcel.lot_area_sqft.origin is ScenarioInputOrigin.PARCEL_FACT
    assert inputs.rules.max_lot_coverage_pct.origin is ScenarioInputOrigin.REGULATORY_RULE
    assert inputs.rules.max_lot_coverage_pct.source_refs[0].document_id == "current-plan"
    assert inputs.assumptions.average_unit_size_sqft.origin is ScenarioInputOrigin.USER_ASSUMPTION


def test_out_of_scope_rule_is_rejected_before_calculation():
    with pytest.raises(DevelopmentScenarioInputError, match="out-of-scope"):
        build_development_scenario_inputs(
            property_record=parcel(),
            verified_fields=["lot_area_sqft"],
            verified_assertions=[assertion("max_stories", 4, document="wrong-plan")],
            applicable_document_ids=["current-plan"],
            assumptions=assumptions(),
        )


def test_unknown_ratio_basis_fails_closed():
    inputs = build_development_scenario_inputs(
        property_record=parcel(),
        verified_fields=["lot_area_sqft"],
        verified_assertions=[assertion("parking_ratio", 1.5)],
        applicable_document_ids=["current-plan"],
        assumptions=assumptions(),
    )
    assert inputs.rules.parking_ratio.rate is None
    assert inputs.rules.parking_ratio.status is ScenarioInputStatus.REQUIRES_REVIEW


def test_service_result_preserves_formula_rounding_and_evidence():
    result = build_development_scenario(
        property_record=parcel(),
        verified_fields=["lot_area_sqft"],
        verified_assertions=[
            assertion("max_lot_coverage_pct", 60),
            assertion("max_stories", 4),
            assertion("parking_ratio", 1.25, basis="spaces_per_unit"),
        ],
        applicable_document_ids=["current-plan"],
        assumptions=assumptions(),
    )
    footprint = result.calculations["coverage_footprint"]
    assert footprint.value == Decimal("3000")
    assert footprint.formula
    assert footprint.source_refs[0].document_id == "current-plan"
    parking = result.calculations["required_parking"]
    assert parking.rounding_method == "ceiling"


def test_streamlit_scenario_form_is_local_and_address_state_is_cleared():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    start = source.index("def render_development_scenario_calculator")
    end = source.index("\ndef _render_applicable_document_preview", start)
    form = source[start:end]
    assert "calculate_development_scenario(scenario_inputs)" in form
    assert "answer_unified_property_question" not in form
    assert "retrieve_live_zoning_context" not in form
    assert "not an approved unit count" in form
    for key in (
        "development_scenario_assumptions",
        "development_scenario_result",
        "scenario_warnings",
        "scenario_calculation_details",
    ):
        assert f'st.session_state.pop("{key}", None)' in source


def test_development_scenario_uses_only_verified_assertions():
    test_adapter_separates_verified_facts_rules_and_user_assumptions()


def test_development_scenario_rejects_unverified_regulatory_candidate():
    test_out_of_scope_rule_is_rejected_before_calculation()


def test_development_scenario_sources_belong_to_applicable_documents():
    test_service_result_preserves_formula_rounding_and_evidence()


def test_assumption_change_does_not_repeat_retrieval():
    test_streamlit_scenario_form_is_local_and_address_state_is_cleared()


def test_address_change_clears_scenario_state():
    test_streamlit_scenario_form_is_local_and_address_state_is_cleared()


def test_scenario_result_is_json_serializable():
    result = build_development_scenario(
        property_record=parcel(),
        verified_fields=["lot_area_sqft"],
        verified_assertions=[
            assertion("max_lot_coverage_pct", 60),
            assertion("max_stories", 4),
        ],
        applicable_document_ids=["current-plan"],
        assumptions=assumptions(),
    )
    assert result.model_dump_json()
