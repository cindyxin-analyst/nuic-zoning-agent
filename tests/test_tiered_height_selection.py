import pytest

from src.tiered_development_standards import select_tiered_height, validate_height_selection
from tests.tiered_height_helpers import tables


@pytest.mark.parametrize(
    ("area", "minimum", "minimum_ft", "maximum", "maximum_ft"),
    [
        (3500, 3, 35, 4, 45),
        (4592, 3, 35, 5, 55),
        (10000, 4, 45, 6, 65),
        (25000, 4, 45, 8, 85),
    ],
)
def test_standard_tier_selection(area, minimum, minimum_ft, maximum, maximum_ft):
    standard, transit = tables()
    result = select_tiered_height(
        lot_area_sqft=area,
        transit_proximity_verified=False,
        standard_table=standard,
        transit_table=transit,
    )
    assert result.selection_status == "selected"
    assert result.selected_scenario == "standard"
    assert (
        result.selected_tier.minimum_stories,
        result.selected_tier.minimum_height_ft,
        result.selected_tier.maximum_stories,
        result.selected_tier.maximum_height_ft,
    ) == (minimum, minimum_ft, maximum, maximum_ft)
    assert validate_height_selection(
        result,
        lot_area_sqft=area,
        transit_proximity_verified=False,
        standard_table=standard,
        transit_table=transit,
    )


def test_missing_lot_area_preserves_verified_rule_without_selecting_row():
    standard, transit = tables()
    result = select_tiered_height(
        lot_area_sqft=None,
        transit_proximity_verified=None,
        standard_table=standard,
        transit_table=transit,
    )
    assert result.rule_verified
    assert not result.parcel_application_verified
    assert result.selection_status == "not_selectable"
    assert result.resolution_reason == "missing_lot_area"
    assert standard.tiers
