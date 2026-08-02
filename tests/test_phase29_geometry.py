from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from shapely.geometry import MultiPolygon, Polygon, shape

from src.api import create_app
from src.conversation.dependency import build_recalculation_plan
from src.conversation.patches import apply_assumption_patch
from src.external_sources.registry import get_elevation_source_registry
from src.geometry.controls import apply_coverage_controls
from src.geometry.elevation import (
    MockElevationProvider, OptionalUSGSElevationProvider,
    calculate_average_slope, calculate_grade_change,
    sample_parcel_topography,
)
from src.geometry.envelope import calculate_buildable_envelope
from src.geometry.massing import build_preliminary_massing, calculate_accessory_envelope
from src.geometry.parcel import analyze_parcel_geometry
from src.geometry.runtime import geometry_cache_key
from src.geometry.service import GeometryRepository, analyze_geometry
from src.geometry.validation import validate_parcel_geometry
from src.geometry.visualization import envelope_geojson
from src.schemas.conversation import (
    AssumptionPatch, DevelopmentAssumptions, PropertyConversationState,
)


PARCEL = {"type": "Polygon", "coordinates": [[(0, 0), (100, 0), (100, 200), (0, 200), (0, 0)]]}
FRONT = [{"edge_index": 0, "verified": True, "street_name": "Main Street", "source": "verified parcel-street adjacency"}]
RULES = {
    "min_front_setback_ft": 10, "min_rear_setback_ft": 20,
    "min_side_setback_ft": 5, "max_stories": 3,
}


def parcel_analysis():
    return analyze_parcel_geometry(PARCEL, source_crs="EPSG:3424", street_adjacencies=FRONT)[0]


def envelope(rules=None, scenario=None, assumptions=None, environmental=None):
    return calculate_buildable_envelope(
        {"parcel_geometry": PARCEL}, rules or RULES, parcel_analysis(),
        scenario or {"scenario_id": "base", "story_count": 3},
        assumptions, environmental,
    )


def test_phase29_parcel_projects_in_controlled_crs():
    result, valid = analyze_parcel_geometry(PARCEL, source_crs="EPSG:3424", street_adjacencies=FRONT)
    assert result.geometry_crs == "EPSG:3424"
    assert valid.calculation_crs == "EPSG:3424"


def test_phase29_frontage_requires_verified_adjacency():
    result, _ = analyze_parcel_geometry(PARCEL, source_crs="EPSG:3424")
    assert result.front_edge is None
    assert result.frontage_classification == "Not Determinable"


def test_phase29_unverified_frontage_is_ignored():
    result, _ = analyze_parcel_geometry(PARCEL, source_crs="EPSG:3424", street_adjacencies=[{"edge_index": 0, "verified": False}])
    assert result.front_edge is None


def test_phase29_edge_classification_has_front_rear_sides():
    result = parcel_analysis()
    assert result.front_edge.edge_type == "front"
    assert result.rear_edge.edge_type == "rear"
    assert len(result.side_edges) == 2


def test_phase29_rectangular_dimensions():
    result = parcel_analysis()
    assert result.lot_width_ft == Decimal("100.00")
    assert result.lot_depth_ft == Decimal("200.00")


def test_phase29_multipart_fails_closed():
    multi = MultiPolygon([Polygon([(0, 0), (1, 0), (1, 1), (0, 0)]), Polygon([(2, 0), (3, 0), (3, 1), (2, 0)])])
    with pytest.raises(ValueError, match="MULTIPART"):
        validate_parcel_geometry(multi.__geo_interface__, source_crs="EPSG:3424")


def test_phase29_holes_are_preserved():
    hole = {"type": "Polygon", "coordinates": [[(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)], [(40, 40), (60, 40), (60, 60), (40, 60), (40, 40)]]}
    result = validate_parcel_geometry(hole, source_crs="EPSG:3424")
    assert result.has_holes
    assert "Preserved 1" in " ".join(result.warnings)


def test_phase29_duplicate_vertices_removed():
    parcel = {"type": "Polygon", "coordinates": [[(0, 0), (100, 0), (100, 0), (100, 100), (0, 100), (0, 0)]]}
    result = validate_parcel_geometry(parcel, source_crs="EPSG:3424")
    assert result.duplicate_vertices_removed == 1


def test_phase29_invalid_bowtie_fails_closed():
    parcel = {"type": "Polygon", "coordinates": [[(0, 0), (100, 100), (0, 100), (100, 0), (0, 0)]]}
    with pytest.raises(ValueError, match="INVALID"):
        validate_parcel_geometry(parcel, source_crs="EPSG:3424")


def test_phase29_edge_aware_setbacks():
    result = envelope()
    assert result.calculation_status == "Calculated"
    assert result.estimated_ground_footprint_sqft == Decimal("15300.00")


def test_phase29_missing_frontage_requires_review():
    analysis, _ = analyze_parcel_geometry(PARCEL, source_crs="EPSG:3424")
    result = calculate_buildable_envelope({"parcel_geometry": PARCEL}, RULES, analysis, {"scenario_id": "x", "story_count": 1})
    assert result.calculation_status == "Requires Review"
    assert "FRONTAGE_NOT_DETERMINABLE" in result.missing_geometry_inputs


def test_phase29_missing_setback_rule_requires_review():
    result = envelope({"min_front_setback_ft": 10, "max_stories": 1})
    assert result.calculation_status == "Requires Review"


def test_phase29_building_depth_originates_at_frontage():
    result = envelope({**RULES, "max_building_depth_ft": 100})
    # The 100-foot maximum depth is measured from the lot frontage; the
    # 10-foot front setback therefore leaves 90 feet of usable depth.
    assert result.estimated_ground_footprint_sqft == Decimal("8100.00")


def test_phase29_building_coverage_is_separate_control():
    result = envelope({**RULES, "max_building_coverage_pct": 40})
    assert result.estimated_ground_footprint_sqft == Decimal("8000.00")


def test_phase29_lot_coverage_not_equated_to_building():
    _, metadata = apply_coverage_controls(PARCEL, PARCEL, max_lot_coverage_pct=50)
    assert metadata["selected_governing_footprint"] == Decimal("20000.00")
    assert "beyond the principal building" in metadata["warnings"][0]


def test_phase29_open_space_can_control_envelope():
    result = envelope({**RULES, "min_open_space_sqft": 10000})
    assert result.estimated_ground_footprint_sqft == Decimal("10000.00")


def test_phase29_courtyard_reduces_envelope():
    base = envelope()
    result = envelope(assumptions={"courtyard_area_sqft": 1000, "courtyard_width_ft": 20})
    assert result.estimated_ground_footprint_sqft == base.estimated_ground_footprint_sqft - Decimal("1000.00")


def test_phase29_story_level_gfa():
    result = envelope()
    assert result.estimated_total_gross_envelope_sqft == result.estimated_ground_footprint_sqft * 3


def test_phase29_verified_stepback_reduces_upper_stories():
    result = envelope({**RULES, "stepback_rules": [{"verified": True, "begins_above_story": 1, "edge_type": "front", "distance_ft": 10, "rule_id": "step"}]})
    assert result.story_envelopes[1].net_envelope_area_sqft < result.story_envelopes[0].net_envelope_area_sqft


def test_phase29_conflicting_stepback_fails_closed():
    stepbacks = [{"verified": True, "begins_above_story": 1, "edge_type": "front", "distance_ft": d} for d in (5, 10)]
    result = envelope({**RULES, "stepback_rules": stepbacks})
    assert result.calculation_status == "Requires Review"
    assert "STEPBACK_RULE_CONFLICT" in result.story_envelopes[-1].warnings


def test_phase29_unverified_environmental_overlay_not_deducted():
    base = envelope()
    exclusion = {"type": "Polygon", "coordinates": [[(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)]]}
    result = envelope(environmental={"findings": [{"exclusion_geometry": exclusion, "geometry_exclusion_verified": False}]})
    assert result.estimated_ground_footprint_sqft == base.estimated_ground_footprint_sqft


def test_phase29_verified_environmental_exclusion_deducted():
    exclusion = {"type": "Polygon", "coordinates": [[(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)]]}
    result = envelope(environmental={"findings": [{"exclusion_geometry": exclusion, "geometry_exclusion_verified": True}]})
    assert result.excluded_area_sqft > 0


def test_phase29_by_right_excess_stories_fail_closed():
    result = envelope(scenario={"scenario_id": "bad", "story_count": 4})
    assert result.calculation_status == "Requires Review"


def test_phase29_approval_dependent_excess_stories_are_labeled():
    result = envelope(scenario={"scenario_id": "hyp", "story_count": 4, "approval_dependent": True})
    assert result.calculation_status == "Calculated"
    assert "Approval-dependent" in " ".join(result.warnings)


def test_phase29_preliminary_massing_uses_story_envelopes():
    result = build_preliminary_massing(envelope(), floor_to_floor_height_ft=11)
    assert result.estimated_building_height_ft == Decimal("33")
    assert len(result.story_volumes) == 3


def test_phase29_accessory_requires_verified_rule():
    result = calculate_accessory_envelope(parcel_analysis(), area_sqft=500)
    assert result.calculation_status == "Requires Review"


def test_phase29_accessory_kept_separate():
    result = calculate_accessory_envelope(parcel_analysis(), area_sqft=500, rule_verified=True)
    assert result.estimated_area_sqft == Decimal("500")
    assert "separate" in result.warnings[0]


def test_phase29_mock_topography_samples():
    result = sample_parcel_topography(PARCEL, MockElevationProvider(), source_crs="EPSG:3424")
    assert result.sample_count > 4
    assert result.topography_status == "Verified Public Elevation Screening"
    assert result.survey_required


def test_phase29_low_resolution_requires_survey():
    result = sample_parcel_topography(PARCEL, MockElevationProvider(resolution_ft=1000), source_crs="EPSG:3424")
    assert result.topography_status == "Requires Topographic Survey"


def test_phase29_unavailable_topography_fails_closed():
    result = sample_parcel_topography(PARCEL, OptionalUSGSElevationProvider(), source_crs="EPSG:3424")
    assert result.topography_status == "Source Unavailable"


def test_phase29_grade_and_slope_are_deterministic():
    assert calculate_grade_change(Decimal("5"), Decimal("17")) == Decimal("12")
    assert calculate_average_slope(Decimal("10"), 100) == Decimal("10")


def test_phase29_elevation_registry():
    ids = {item.source_id for item in get_elevation_source_registry()}
    assert {"usgs_3dep_elevation", "local_dem_raster", "state_county_elevation"} <= ids


def test_phase29_service_persists_result():
    repository = GeometryRepository()
    result = analyze_geometry(property_context={}, verified_zoning_rules=RULES, parcel_geometry=PARCEL, source_crs="EPSG:3424", street_adjacencies=FRONT, scenario={"scenario_id": "base", "story_count": 3}, repository=repository)
    assert repository.get(result["analysis_id"])["buildable_envelope"].calculation_status == "Calculated"


def test_phase29_geojson_has_parcel_and_stories():
    result = envelope()
    payload = envelope_geojson(result)
    assert payload["type"] == "FeatureCollection"
    assert len(payload["features"]) == 4


def test_phase29_cache_key_is_deterministic_and_rule_sensitive():
    first = geometry_cache_key("abc", RULES, {"stories": 3}, {})
    assert first == geometry_cache_key("abc", dict(reversed(list(RULES.items()))), {"stories": 3}, {})
    assert first != geometry_cache_key("abc", {**RULES, "max_stories": 4}, {"stories": 3}, {})


def assumptions(**updates):
    return DevelopmentAssumptions(assumption_set_id="a", **updates)


def test_phase29_geometry_assumption_patch():
    patch, updated = apply_assumption_patch(assumptions(), {"courtyard_area_sqft": 1000})
    assert patch.validation_status == "Valid"
    assert updated.courtyard_area_sqft == Decimal("1000")


def test_phase29_negative_geometry_assumption_rejected():
    patch, updated = apply_assumption_patch(assumptions(), {"preferred_building_depth_ft": -1})
    assert patch.validation_status == "Invalid"
    assert updated is None


def test_phase29_verified_setback_edit_rejected():
    patch, _ = apply_assumption_patch(assumptions(), {"min_front_setback_ft": 5})
    assert patch.rejected_changes["min_front_setback_ft"] == "VERIFIED_FACT_EDIT_REJECTED"


def test_phase29_geometry_dependency_propagates():
    class State:
        verified_rules = {"max_stories": 3}
    patch = AssumptionPatch(patch_id="p", requested_changes={}, accepted_changes={"courtyard_area_sqft": 100}, validation_status="Valid")
    plan = build_recalculation_plan(State(), patch)
    assert plan.calculators_to_run[0] == "geometry"
    assert "financial" in plan.dirty_nodes
    assert not plan.retrieval_steps_to_run


def test_phase29_geometry_api_round_trip():
    client = TestClient(create_app())
    response = client.post("/geometry/analyze", json={"verified_zoning_rules": RULES, "parcel_geometry": PARCEL, "source_crs": "EPSG:3424", "street_adjacencies": FRONT, "scenario": {"scenario_id": "base", "story_count": 3}})
    assert response.status_code == 200
    identifier = response.json()["analysis_id"]
    assert client.get(f"/geometry/{identifier}").status_code == 200
    assert client.get(f"/geometry/{identifier}/geojson").json()["type"] == "FeatureCollection"


def test_phase29_api_rejects_internal_path():
    client = TestClient(create_app())
    response = client.post("/geometry/analyze", json={"property_context": {"internal_path": "secret"}, "verified_zoning_rules": RULES, "parcel_geometry": PARCEL, "source_crs": "EPSG:3424", "street_adjacencies": FRONT, "scenario": {"scenario_id": "base", "story_count": 3}})
    assert response.status_code == 422


def test_phase29_topography_endpoint_disabled_by_default():
    client = TestClient(create_app())
    response = client.post("/topography/analyze", json={"parcel_geometry": PARCEL, "source_crs": "EPSG:3424"})
    assert response.status_code == 503


def test_phase29_health_is_public_safe():
    client = TestClient(create_app())
    geometry = client.get("/health/geometry").json()
    elevation = client.get("/health/elevation-sources").json()
    assert geometry["calculation_crs"] == "EPSG:3424"
    text = str(elevation).lower()
    assert "path" not in text and "url" not in text and "key" not in text
