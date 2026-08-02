from pathlib import Path

import streamlit_app as app
from src.calculations.development_scenario_calculator import (
    calculate_development_scenario,
)
from src.schemas.development_scenario import (
    RiskAudience,
    ScenarioInputOrigin,
    ScenarioInputStatus,
    ScenarioNumericInput,
)
from src.services.development_risk_service import (
    HUMAN_REVIEW_MESSAGE,
    build_development_risks,
    decision_maker_risks,
    technical_audit_risks,
)
from tests.test_phase19_1_regulatory_propagation import _build


def _state(*, coverage: bool = False, unresolved_coverage: bool = False):
    analysis = _build(coverage=coverage)
    inputs = analysis.scenario_inputs.model_copy(
        update={"assumptions": app.default_development_scenario_assumptions()}
    )
    if unresolved_coverage:
        inputs = inputs.model_copy(
            update={"rules": inputs.rules.model_copy(
                update={"max_lot_coverage_pct": ScenarioNumericInput(
                    status=ScenarioInputStatus.NOT_FOUND_IN_APPLICABLE_SOURCES,
                    origin=ScenarioInputOrigin.REGULATORY_RULE,
                )}
            )}
        )
    result = calculate_development_scenario(inputs)
    return analysis, inputs, result


def _public(*, coverage: bool = False, unresolved_coverage: bool = False):
    analysis, inputs, result = _state(
        coverage=coverage, unresolved_coverage=unresolved_coverage
    )
    return decision_maker_risks(
        build_development_risks(
            inputs=inputs,
            result=result,
            geospatial_status=analysis.geospatial_verification,
        )
    )


def test_verified_max_stories_does_not_generate_missing_story_risk():
    assert all(risk.root_input != "max_stories" for risk in _public())


def test_verified_lot_area_does_not_generate_missing_lot_area_risk():
    assert all(risk.code != "missing_lot_area" for risk in _public())


def test_phase19_formula_metadata_suppresses_legacy_formula_risk():
    _, inputs, result = _state(coverage=True)
    assert result.calculations["coverage_footprint"].formula
    assert result.calculations["coverage_footprint"].input_names
    risks = build_development_risks(inputs=inputs, result=result)
    assert all("formula" not in risk.code for risk in risks)


def test_missing_coverage_generates_one_root_risk():
    risks = _public(unresolved_coverage=True)
    assert [risk.code for risk in risks].count("maximum_lot_coverage_unresolved") == 1


def test_missing_coverage_downstream_blocks_are_not_duplicated():
    coverage = next(
        risk for risk in _public(unresolved_coverage=True)
        if risk.code == "maximum_lot_coverage_unresolved"
    )
    assert "Estimated Unit Count" in coverage.affected_outputs
    assert not any(
        "missing footprint" in risk.message.casefold()
        for risk in _public(unresolved_coverage=True)
    )


def test_document_diagnostics_are_not_shown_in_key_risks():
    _, inputs, result = _state()
    risks = build_development_risks(
        inputs=inputs,
        result=result,
        technical_diagnostics=["Document resolver warning: missing chunk ID"],
    )
    assert all("chunk" not in risk.message.casefold() for risk in decision_maker_risks(risks))


def test_internal_source_errors_remain_in_technical_audit():
    _, inputs, result = _state()
    risks = build_development_risks(
        inputs=inputs,
        result=result,
        technical_diagnostics=["Source index diagnostic: missing chunk ID"],
    )
    audit = technical_audit_risks(risks)
    assert len(audit) == 1
    assert audit[0].audience is RiskAudience.TECHNICAL_AUDIT


def test_key_risks_use_canonical_field_names():
    root_inputs = {risk.root_input for risk in _public()}
    assert "lot_area" not in root_inputs
    assert "maximum_stories" not in root_inputs


def test_not_regulated_coverage_does_not_generate_missing_coverage_risk():
    _, inputs, result = _state()
    not_regulated = ScenarioNumericInput(
        status=ScenarioInputStatus.NOT_APPLICABLE,
        origin=ScenarioInputOrigin.REGULATORY_RULE,
        note="Envelope is controlled by setbacks and stepbacks.",
    )
    inputs = inputs.model_copy(
        update={"rules": inputs.rules.model_copy(
            update={"max_lot_coverage_pct": not_regulated}
        )}
    )
    result = calculate_development_scenario(inputs)
    risks = build_development_risks(inputs=inputs, result=result)
    assert all(risk.code != "maximum_lot_coverage_unresolved" for risk in risks)
    assert "max_lot_coverage_pct" not in result.missing_inputs


def test_risk_includes_actionable_resolution():
    assert all(risk.resolution for risk in _public())


def test_human_review_message_is_always_present():
    assert "licensed architect" in HUMAN_REVIEW_MESSAGE
    assert "Jersey City zoning officials" in HUMAN_REVIEW_MESSAGE
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    assert "st.info(HUMAN_REVIEW_MESSAGE)" in source


def test_building_form_condition_generates_design_review_risk():
    assert any(risk.code == "building_form_conditional" for risk in _public())


def test_actual_width_depth_review_is_not_confused_with_minimum_requirements():
    risk = next(
        risk for risk in _public()
        if risk.code == "actual_lot_dimensions_unverified"
    )
    assert risk.root_input == "lot_width_ft,lot_depth_ft"
    assert "minimum" not in risk.message.casefold()
