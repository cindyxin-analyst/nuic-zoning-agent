from decimal import Decimal

import pytest

from src.calculations.development_scenario_calculator import (
    calculate_development_scenario,
)
from src.schemas.development_scenario import (
    FootprintCalculationMode,
    ScenarioCalculationStatus,
    ScenarioInputOrigin,
    ScenarioInputStatus,
    ScenarioNumericInput,
    SetbackInputs,
    StoryFloorPlateTier,
)
from tests.test_development_scenario_calculator import inputs, numeric
from tests.test_phase19_1_regulatory_propagation import _build


def _not_applicable():
    return ScenarioNumericInput(
        status=ScenarioInputStatus.NOT_APPLICABLE,
        origin=ScenarioInputOrigin.REGULATORY_RULE,
    )


def _assumed(value=8000, *, percentage=None, stories=None):
    analysis = _build()
    scenario = analysis.scenario_inputs
    assumptions = scenario.assumptions.model_copy(
        update={
            "planning_efficiency_pct": numeric(80),
            "average_unit_size_sqft": numeric(750),
            "ground_floor_nonresidential_sqft": numeric(0),
            "parking_area_sqft": numeric(0),
            "other_nonresidential_sqft": numeric(0),
            "parking_spaces_per_unit": numeric(1),
            "average_floor_to_floor_height_ft": numeric(10),
            "scenario_stories": numeric(stories) if stories else None,
            "assumed_average_floor_plate_sqft": (
                numeric(value) if percentage is None else None
            ),
            "assumed_floor_plate_pct_of_lot": (
                numeric(percentage) if percentage is not None else None
            ),
        }
    )
    rules = scenario.rules.model_copy(
        update={"max_lot_coverage_pct": _not_applicable()}
    )
    return scenario.model_copy(update={"rules": rules, "assumptions": assumptions})


def _geometry(*, depth_limit=None, coverage_not_applicable=True):
    setbacks = SetbackInputs(
        front_ft=numeric(10, rule=True),
        rear_ft=numeric(20, rule=True),
        side_left_ft=numeric(5, rule=True),
        side_right_ft=numeric(5, rule=True),
    )
    scenario = inputs(
        width=60, depth=150, shape="rectangular", apply=True, setbacks=setbacks,
        coverage=None if coverage_not_applicable else 85,
    )
    rules = scenario.rules.model_copy(
        update={
            "max_lot_coverage_pct": (
                _not_applicable()
                if coverage_not_applicable
                else scenario.rules.max_lot_coverage_pct
            ),
            "max_building_depth_ft": (
                numeric(depth_limit, rule=True) if depth_limit else scenario.rules.max_building_depth_ft
            ),
        }
    )
    return scenario.model_copy(update={"rules": rules})


def test_not_applicable_coverage_does_not_block_geometry_path():
    result = calculate_development_scenario(_geometry())
    assert result.calculations["coverage_footprint"].status is ScenarioCalculationStatus.NOT_APPLICABLE
    assert result.calculations["buildable_footprint"].value == 6000


def test_not_applicable_coverage_is_excluded_from_controlling_minimum():
    result = calculate_development_scenario(_geometry())
    assert result.footprint_calculation_mode is FootprintCalculationMode.GEOMETRY_CONTROLLED
    assert result.calculations["buildable_footprint"].controlling_constraint == "Setbacks"


def test_geometry_controlled_footprint_uses_verified_building_depth():
    result = calculate_development_scenario(_geometry(depth_limit=80))
    assert result.calculations["buildable_footprint"].value == 4000
    assert "maximum building depth" in result.calculations["setback_footprint"].formula


def test_geometry_controlled_footprint_uses_verified_setbacks():
    assert calculate_development_scenario(_geometry()).calculations[
        "setback_footprint"
    ].value == 50 * 120


def test_stepback_tiers_do_not_use_one_floor_plate_for_all_stories():
    scenario = _geometry()
    tiers = [
        StoryFloorPlateTier(
            min_story=1, max_story=2, floor_plate_sqft=numeric(6000, rule=True)
        ),
        StoryFloorPlateTier(
            min_story=3, max_story=5, floor_plate_sqft=numeric(4000, rule=True)
        ),
    ]
    scenario = scenario.model_copy(
        update={"rules": scenario.rules.model_copy(
            update={"story_floor_plate_tiers": tiers, "stepback_rules_present": True}
        )}
    )
    result = calculate_development_scenario(scenario)
    assert result.calculations["story_gfa"].value == 24000
    assert result.calculations["story_gfa"].value != 6000 * 5


def test_user_assumed_floor_plate_enables_partial_scenario_calculation():
    result = calculate_development_scenario(_assumed())
    assert result.calculations["buildable_footprint"].value == 8000
    assert result.status is ScenarioCalculationStatus.PARTIALLY_CALCULATED


def test_user_assumed_floor_plate_is_labeled_as_assumption():
    result = calculate_development_scenario(_assumed())
    footprint = result.calculations["buildable_footprint"]
    assert footprint.status is ScenarioCalculationStatus.ASSUMPTION_BASED_ESTIMATE
    assert footprint.verification_needed


def test_assumed_floor_plate_cannot_exceed_lot_area():
    with pytest.raises(ValueError, match="cannot exceed lot area"):
        calculate_development_scenario(_assumed(20000))


@pytest.mark.parametrize("percentage", [0, 101])
def test_assumed_floor_plate_percentage_is_validated(percentage):
    with pytest.raises(ValueError):
        calculate_development_scenario(_assumed(percentage=percentage))


def test_assumption_based_footprint_propagates_to_gfa():
    result = calculate_development_scenario(_assumed())
    assert result.calculations["story_gfa"].value == 48000
    assert result.calculations["gross_floor_area"].value == 48000


def test_assumption_based_gfa_propagates_to_unit_estimate():
    result = calculate_development_scenario(_assumed())
    assert result.calculations["net_residential_area"].value == 38400
    assert result.calculations["area_units"].raw_value == Decimal("51.2")
    assert result.calculations["estimated_units"].value == 51


def test_assumption_based_result_is_not_reported_as_by_right():
    warnings = calculate_development_scenario(_assumed()).calculations[
        "buildable_footprint"
    ].warnings
    assert any("not a verified by-right" in warning for warning in warnings)


def test_verified_geometry_takes_priority_over_user_assumption():
    scenario = _geometry(depth_limit=80)
    scenario = scenario.model_copy(
        update={"assumptions": scenario.assumptions.model_copy(
            update={"assumed_average_floor_plate_sqft": numeric(3000)}
        )}
    )
    result = calculate_development_scenario(scenario)
    assert result.footprint_calculation_mode is FootprintCalculationMode.GEOMETRY_CONTROLLED
    assert result.calculations["buildable_footprint"].value == 3000


def test_scenario_above_max_stories_is_noncompliant():
    result = calculate_development_scenario(_assumed(stories=7))
    assert result.calculations["story_gfa"].status is ScenarioCalculationStatus.NONCOMPLIANT_SCENARIO
    assert result.lot_eligibility.checks["stories"].status == "fail"


def test_scenario_height_compares_against_verified_maximum():
    result = calculate_development_scenario(_assumed())
    assert result.calculations["height_check"].value == 60
    assert result.lot_eligibility.checks["height"].status == "pass"
