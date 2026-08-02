from decimal import Decimal

import streamlit_app as app
from src.calculations.development_scenario_calculator import calculate_development_scenario
from tests.test_phase19_1_regulatory_propagation import _build


def _scenario():
    analysis = _build(coverage=True)
    inputs = analysis.scenario_inputs.model_copy(
        update={"assumptions": app.default_development_scenario_assumptions()}
    )
    return analysis, calculate_development_scenario(inputs)


def test_eligibility_preserves_actual_and_required_lot_area():
    _, result = _scenario()
    check = result.lot_eligibility.checks["lot_area"]
    assert check.actual_value == Decimal("17952.84")
    assert check.required_value == Decimal("2500.0")
    assert check.units == "sqft"
    assert check.status == "pass"


def test_eligibility_preserves_minimum_lot_width():
    _, result = _scenario()
    check = result.lot_eligibility.checks["lot_width"]
    assert check.required_value == Decimal("25.0")
    assert check.units == "ft"
    assert check.status == "requires_review"


def test_minimum_lot_width_is_not_used_as_actual_width():
    _, result = _scenario()
    assert result.lot_eligibility.checks["lot_width"].actual_value is None


def test_eligibility_preserves_minimum_lot_depth():
    _, result = _scenario()
    check = result.lot_eligibility.checks["lot_depth"]
    assert check.required_value == Decimal("100.0")
    assert check.units == "ft"
    assert check.status == "requires_review"


def test_minimum_lot_depth_is_not_used_as_actual_depth():
    _, result = _scenario()
    assert result.lot_eligibility.checks["lot_depth"].actual_value is None


def test_story_eligibility_compares_scenario_to_maximum():
    _, result = _scenario()
    check = result.lot_eligibility.checks["stories"]
    assert check.actual_value == Decimal("6")
    assert check.required_value == Decimal("6")
    assert check.status == "pass"


def test_height_eligibility_compares_assumed_height_to_maximum():
    _, result = _scenario()
    check = result.lot_eligibility.checks["height"]
    assert check.actual_value == Decimal("60")
    assert check.required_value == Decimal("65.0")
    assert check.status == "pass"
    assert "user-assumed floor-to-floor height" in check.reason


def test_building_form_is_rendered_as_design_review_constraint():
    _, result = _scenario()
    check = result.lot_eligibility.checks["building_form"]
    assert check.status == "requires_review"
    assert "selected height tier" in check.required_value
    assert "architect/planner" in check.reason


def test_eligibility_and_verified_regulatory_inputs_are_consistent():
    analysis, result = _scenario()
    checks = result.lot_eligibility.checks
    assert checks["lot_area"].required_value == analysis.scenario_inputs.rules.minimum_lot_area_sqft.value
    assert checks["stories"].required_value == analysis.scenario_inputs.rules.max_stories.value
    assert checks["height"].required_value == analysis.scenario_inputs.rules.max_height_ft.value


def test_eligibility_sources_preserve_parcel_and_rule_provenance():
    _, result = _scenario()
    check = result.lot_eligibility.checks["lot_area"]
    assert check.actual_source_refs[0].document_id.startswith("parcel:")
    assert check.requirement_source_refs[0].document_id == "jackson_hill_rdp"
    assert check.actual_source_refs != check.requirement_source_refs


def test_streamlit_eligibility_table_renders_values_and_status(monkeypatch):
    _, result = _scenario()
    captured = {}

    class FakeStreamlit:
        def markdown(self, value):
            captured["heading"] = value

        def dataframe(self, frame, **kwargs):
            captured["rows"] = frame.to_dict(orient="records")

    monkeypatch.setattr(app, "st", FakeStreamlit())
    app.render_scenario_eligibility(result.model_dump(mode="json"))
    rows = {row["Requirement"]: row for row in captured["rows"]}
    assert rows["Lot Area"]["Actual / Scenario"] == "17,952.84 sqft"
    assert rows["Lot Area"]["Required Standard"] == "2,500 sqft"
    assert rows["Lot Area"]["Result"] == "Pass"
    assert rows["Lot Width"]["Actual / Scenario"] == "Requires review"
    assert rows["Lot Width"]["Required Standard"] == "25 ft"
    assert rows["Height"]["Actual / Scenario"] == "60 ft"
    assert rows["Height"]["Required Standard"] == "65 ft"
