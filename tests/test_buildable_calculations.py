from src.buildable_calculations import (
    DeliverabilityStatus,
    calculate_gross_envelope,
    calculate_setback_polygon,
    classify_required_relief,
    compare_proposal_to_rules,
    evaluate_deliverability_gate,
    select_height_tier,
)


def test_height_tier_is_deterministic():
    result = select_height_tier(
        [{"min_lot_area_sqft": 0, "max_lot_area_sqft": 4999, "max_stories": 4},
         {"min_lot_area_sqft": 5000, "max_lot_area_sqft": None, "max_stories": 5}],
        6000, input_sources={"lot": "parcel", "tiers": "Table 1.1"},
    )
    assert result.output["max_stories"] == 5
    assert result.reproducible


def test_geospatial_adapter_remains_fail_closed():
    result = calculate_setback_polygon(
        {"status": "unresolved", "setback_polygon": {"invented": True}},
        input_sources={"geometry": "phase16"},
    )
    assert result.output is None
    assert result.reproducible is False


def test_gross_envelope_and_relief_classification():
    gross = calculate_gross_envelope([1000, 1000, 800], input_sources={"plates": "phase16"})
    assert gross.output == 2800
    comparison = compare_proposal_to_rules(
        {"desired_stories": 6, "desired_height_ft": 70, "parking_spaces": 10},
        {"max_stories": 5, "max_height_ft": 60, "parking_maximum": 20},
        input_sources={"rules": "validated"},
    )
    relief = classify_required_relief(
        comparison, use_permitted=True, plan_deviation_path_verified=True,
        input_sources={"comparison": "calculation"},
    )
    assert relief.output == "likely_deviation_required"


def test_deliverability_gate_blocks_global_conflict_and_missing_spatial():
    fields = dict(
        controlling_zoning_verified=True, current_document_verified=True,
        parcel_geometry_verified=False, use_resolved=True, height_resolved=True,
        setbacks_resolved=False, parking_resolved=True,
        historic_overlay_resolved=True, flood_environment_checked=True,
        calculations_reproducible=False, blocking_conflicts=[],
    )
    assert evaluate_deliverability_gate(**fields).status is DeliverabilityStatus.NOT_ENOUGH_INFORMATION
    fields["blocking_conflicts"] = ["conflicting adopted height tables"]
    assert evaluate_deliverability_gate(**fields).status is DeliverabilityStatus.CONFLICTING_SOURCES
