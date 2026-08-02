from src.calculations.preliminary_envelope import calculate_preliminary_envelope
from src.calculations.unit_capacity import calculate_preliminary_unit_capacity
from src.schemas.property import ZoningRecord
from src.schemas.unit_capacity import (
    PlanningAssumptionSource,
    UnitCapacityAssumptions,
)
from src.services.development_analysis_service import build_development_analysis
from tests.phase16_helpers import assertion, base_resolution, property_record, validation


def test_envelope_and_units_are_reproducible_with_stable_rounding_and_units():
    parcel = property_record(area=5001.0)
    assertions = (
        assertion("max_lot_coverage_pct", 66.67),
        assertion("max_stories", 3),
    )
    deterministic = calculate_preliminary_envelope(5001.0, 66.67, 3)
    units = calculate_preliminary_unit_capacity(
        envelope=deterministic,
        assumptions=UnitCapacityAssumptions(
            planning_efficiency_pct=80.0,
            average_unit_size_sq_ft=800.0,
            source=PlanningAssumptionSource.PROJECT_SPECIFIC,
            assumption_name="Acceptance fixture",
            notes=["Deterministic test assumption."],
        ),
    )
    result = build_development_analysis(
        address="1 Test Street",
        property_record=parcel,
        zoning_record=ZoningRecord(base_zone="R-1"),
        applicable_documents=base_resolution(),
        validation_result=validation(*assertions),
        calculation_result=type("UnitResult", (), {"estimate": units})(),
    )
    footprint = result.calculations["maximum_footprint"]
    gross = result.calculations["gross_envelope"]
    unit = result.calculations["estimated_unit_capacity"]
    rerun = calculate_preliminary_envelope(
        footprint.inputs["lot_area_sqft"],
        footprint.inputs["max_lot_coverage_pct"],
        gross.inputs["max_stories"],
    )
    assert footprint.value == rerun.coverage_limited_footprint_sq_ft
    assert gross.value == rerun.preliminary_gross_envelope_sq_ft
    assert footprint.unit == gross.unit == "sq ft"
    assert unit.unit == "units"
    assert unit.value == units.preliminary_unit_planning_estimate
    assert footprint.source_ids and gross.source_ids


def test_each_missing_dependency_prevents_unsupported_calculation():
    cases = [
        (None, validation(assertion("max_lot_coverage_pct", 60.0), assertion("max_stories", 3)), "verified lot_area_sqft"),
        (5000.0, validation(assertion("max_stories", 3)), "verified max_lot_coverage_pct"),
        (5000.0, validation(assertion("max_lot_coverage_pct", 60.0)), "verified max_stories"),
    ]
    for area, validated, dependency in cases:
        result = build_development_analysis(
            address="1 Test Street",
            property_record=property_record(area=area),
            zoning_record=ZoningRecord(base_zone="R-1"),
            applicable_documents=base_resolution(),
            validation_result=validated,
        )
        assert result.calculations["maximum_footprint"].value is None
        assert result.calculations["gross_envelope"].value is None
        assert dependency in result.calculations["gross_envelope"].missing_dependencies
