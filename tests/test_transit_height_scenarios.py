import pytest

from src.tiered_development_standards import select_tiered_height
from tests.tiered_height_helpers import tables


@pytest.mark.parametrize(("area", "stories", "feet"), [(5000, 6, 65), (10000, 8, 85)])
def test_verified_transit_proximity_selects_transit_table(area, stories, feet):
    standard, transit = tables()
    result = select_tiered_height(
        lot_area_sqft=area,
        transit_proximity_verified=True,
        standard_table=standard,
        transit_table=transit,
    )
    assert result.selected_scenario == "transit_proximity"
    assert (result.selected_tier.maximum_stories, result.selected_tier.maximum_height_ft) == (
        stories, feet
    )


def test_unknown_transit_keeps_both_grounded_scenarios():
    standard, transit = tables()
    result = select_tiered_height(
        lot_area_sqft=4592,
        transit_proximity_verified=None,
        standard_table=standard,
        transit_table=transit,
    )
    assert result.selection_status == "multiple_scenarios"
    assert (result.standard_scenario_tier.maximum_stories, result.standard_scenario_tier.maximum_height_ft) == (5, 55)
    assert (result.transit_scenario_tier.maximum_stories, result.transit_scenario_tier.maximum_height_ft) == (6, 65)
    assert result.resolution_reason == "verified_conditional_scenarios"
