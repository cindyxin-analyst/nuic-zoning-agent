from src.plan_map_resolver import assess_bonus_eligibility
from src.schemas.plan_maps import MapEligibilityResult


def test_unresolved_bonus_never_overwrites_base_maximum():
    result = assess_bonus_eligibility(
        map_result=MapEligibilityResult(spatial_status="unresolved", applicable_rule="corner_bonus"),
        lot_area_eligible=True, sidewalk_eligible=None, use_eligible=None, design_eligible=None,
        base_max_stories=3, base_max_height_ft=34,
        candidate_bonus_stories=5, candidate_bonus_height_ft=60,
    )
    assert result.final_status == "unresolved"
    assert result.base_max_stories == 3
    assert result.bonus_max_stories is None
