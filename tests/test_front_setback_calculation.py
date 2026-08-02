from src.schemas.plan_maps import FrontageSidewalkRequirement
from src.spatial.front_setback import calculate_front_setback_by_frontage
from src.spatial.models import CurbDistanceResult


def _curb(value):
    return CurbDistanceResult(frontage_id="f", status="resolved", minimum_valid_distance_ft=value, maximum_valid_distance_ft=value, median_distance_ft=value, controlling_distance_ft=value, measurement_method="test", confidence="high")


def _requirement(value, qa="verified"):
    return FrontageSidewalkRequirement(frontage_street="Main St", frontage_id="f", required_facade_to_curb_width_ft=value, spatial_status="resolved", qa_status=qa)


def test_setback_is_difference_not_map5_width():
    result = calculate_front_setback_by_frontage(_requirement(20), _curb(14))
    assert result.status == "verified"
    assert result.required_property_line_setback_ft == 6


def test_zero_setback_is_not_missing():
    result = calculate_front_setback_by_frontage(_requirement(15), _curb(17))
    assert result.required_property_line_setback_ft == 0


def test_review_required_map_cannot_produce_verified_setback():
    result = calculate_front_setback_by_frontage(_requirement(20, "review_required"), _curb(14))
    assert result.status == "conditional"
    assert result.required_property_line_setback_ft is None
