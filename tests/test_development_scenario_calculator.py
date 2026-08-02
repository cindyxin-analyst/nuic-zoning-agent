from decimal import Decimal as D

import pytest

from src.calculations.development_scenario_calculator import calculate_development_scenario
from src.schemas.development_scenario import *


def ref():
    return [ScenarioEvidenceReference(document_id="applicable_doc", section_id="s", page_number=1, source_index="c")]


def numeric(value, *, rule=False, units=None, status=None):
    origin = ScenarioInputOrigin.REGULATORY_RULE if rule else ScenarioInputOrigin.USER_ASSUMPTION
    return ScenarioNumericInput(value=None if value is None else D(str(value)), units=units, status=status or (ScenarioInputStatus.VERIFIED if rule else ScenarioInputStatus.USER_ASSUMPTION), origin=origin, source_refs=ref() if rule else [])


def missing(rule=True):
    return ScenarioNumericInput(value=None, status=ScenarioInputStatus.NOT_FOUND_IN_APPLICABLE_SOURCES, origin=ScenarioInputOrigin.REGULATORY_RULE if rule else ScenarioInputOrigin.USER_ASSUMPTION)


def inputs(**overrides):
    values = dict(lot=6600, width=None, depth=None, coverage=85, stories=5, height=55, far=None, efficiency=80, unit_size=750, nonres=0, parking_area=0, other=0, density=None, parking=None, open_space=None, shape="unknown", apply=False)
    values.update(overrides)
    ms = missing()
    setbacks = SetbackInputs(front_ft=ms, rear_ft=ms, side_left_ft=ms, side_right_ft=ms)
    return DevelopmentScenarioInputs(
        parcel=DevelopmentScenarioParcelInputs(
            lot_area_sqft=ScenarioNumericInput(value=D(str(values["lot"])), units="sqft", status=ScenarioInputStatus.VERIFIED, origin=ScenarioInputOrigin.PARCEL_FACT),
            lot_width_ft=ScenarioNumericInput(value=D(str(values["width"])), units="ft", status=ScenarioInputStatus.VERIFIED, origin=ScenarioInputOrigin.PARCEL_FACT) if values["width"] else missing(False),
            lot_depth_ft=ScenarioNumericInput(value=D(str(values["depth"])), units="ft", status=ScenarioInputStatus.VERIFIED, origin=ScenarioInputOrigin.PARCEL_FACT) if values["depth"] else missing(False),
            parcel_shape_status=values["shape"],
        ),
        rules=DevelopmentScenarioRuleInputs(
            max_lot_coverage_pct=numeric(values["coverage"], rule=True) if values["coverage"] is not None else missing(),
            max_stories=numeric(values["stories"], rule=True) if values["stories"] is not None else missing(),
            max_height_ft=numeric(values["height"], rule=True) if values["height"] is not None else missing(),
            far=numeric(values["far"], rule=True) if values["far"] is not None else missing(),
            setbacks=overrides.get("setbacks", setbacks),
            density_limit=DensityLimitInput(rate=D(str(values["density"])) if values["density"] else None, basis=overrides.get("density_basis","unknown"), status=ScenarioInputStatus.VERIFIED if values["density"] else ScenarioInputStatus.NOT_FOUND_IN_APPLICABLE_SOURCES, source_refs=ref() if values["density"] else []),
            parking_ratio=ParkingRatioInput(rate=D(str(values["parking"])) if values["parking"] else None, basis=overrides.get("parking_basis","unknown"), status=ScenarioInputStatus.VERIFIED if values["parking"] else ScenarioInputStatus.NOT_FOUND_IN_APPLICABLE_SOURCES, source_refs=ref() if values["parking"] else []),
            open_space_requirement=OpenSpaceRequirementInput(rate=D(str(values["open_space"])) if values["open_space"] else None, basis=overrides.get("open_basis","unknown"), status=ScenarioInputStatus.VERIFIED if values["open_space"] else ScenarioInputStatus.NOT_FOUND_IN_APPLICABLE_SOURCES, source_refs=ref() if values["open_space"] else []),
        ),
        assumptions=DevelopmentScenarioAssumptions(
            planning_efficiency_pct=numeric(values["efficiency"]) if values["efficiency"] is not None else ScenarioNumericInput(status=ScenarioInputStatus.USER_ASSUMPTION_NEEDED, origin=ScenarioInputOrigin.USER_ASSUMPTION),
            average_unit_size_sqft=numeric(values["unit_size"]) if values["unit_size"] is not None else ScenarioNumericInput(status=ScenarioInputStatus.USER_ASSUMPTION_NEEDED, origin=ScenarioInputOrigin.USER_ASSUMPTION),
            ground_floor_nonresidential_sqft=numeric(values["nonres"]),
            scenario_stories=overrides.get("scenario_stories"),
            parking_area_sqft=numeric(values["parking_area"]) if values["parking_area"] is not None else None,
            other_nonresidential_sqft=numeric(values["other"]) if values["other"] is not None else None,
            parking_spaces_per_unit=overrides.get("parking_assumption"),
            average_floor_to_floor_height_ft=overrides.get("floor_height"),
            apply_rectangular_setback_estimate=values["apply"],
        ),
    )


def calc(**kwargs): return calculate_development_scenario(inputs(**kwargs))


def test_calculates_coverage_based_footprint(): assert calc().calculations["coverage_footprint"].value == 5610
def test_calculates_story_based_gross_floor_area(): assert calc().calculations["story_gfa"].value == 28050
def test_calculates_far_based_gross_floor_area_cap(): assert calc(far=4).calculations["far_gfa_cap"].value == 26400
def test_uses_lower_of_story_gfa_and_far_cap(): assert calc(far=4).calculations["gross_floor_area"].value == 26400
def test_calculates_residential_gross_area_after_deductions(): assert calc(nonres=1000, parking_area=500).calculations["residential_gross_area"].value == 26550
def test_calculates_net_residential_area(): assert calc().calculations["net_residential_area"].value == 22440
def test_estimated_unit_count_rounds_down(): assert calc().calculations["estimated_units"].value == 29
def test_required_parking_rounds_up(): assert calc(parking=1.25, parking_basis="spaces_per_unit").calculations["required_parking"].value == 37
def test_density_cap_limits_estimated_unit_count(): assert calc(density=20, density_basis="absolute_units").calculations["estimated_units"].value == 20
def test_missing_coverage_blocks_coverage_footprint(): assert calc(coverage=None).calculations["coverage_footprint"].status is ScenarioCalculationStatus.BLOCKED
def test_missing_efficiency_requires_user_assumption(): assert calc(efficiency=None).calculations["net_residential_area"].status is ScenarioCalculationStatus.BLOCKED
def test_missing_average_unit_size_blocks_unit_estimate(): assert calc(unit_size=None).calculations["area_units"].status is ScenarioCalculationStatus.BLOCKED
def test_unknown_rule_is_not_treated_as_zero(): assert calc(far=None).calculations["far_gfa_cap"].value is None


def test_conflicting_rule_is_not_used():
    item=inputs()
    item.rules.max_lot_coverage_pct=ScenarioNumericInput(status=ScenarioInputStatus.CONFLICT,origin=ScenarioInputOrigin.REGULATORY_RULE)
    assert calculate_development_scenario(item).calculations["coverage_footprint"].status is ScenarioCalculationStatus.BLOCKED


@pytest.mark.parametrize("kwargs", [{"lot":-1},{"efficiency":101},{"unit_size":0},{"nonres":-1}])
def test_negative_and_invalid_inputs_are_rejected(kwargs): 
    with pytest.raises(ValueError): calc(**kwargs)


def test_deductions_cannot_exceed_gross_floor_area():
    with pytest.raises(ValueError): calc(nonres=30000)


def test_calculation_preserves_rule_source_provenance(): assert calc().calculations["coverage_footprint"].source_refs[0].document_id=="applicable_doc"
def test_user_assumption_is_not_reported_as_regulation(): assert calc().calculations["net_residential_area"].input_origins["planning_efficiency_pct"] is ScenarioInputOrigin.USER_ASSUMPTION


def test_calculates_rectangular_setback_envelope():
    s=SetbackInputs(front_ft=numeric(10,rule=True),rear_ft=numeric(20,rule=True),side_left_ft=numeric(5,rule=True),side_right_ft=numeric(5,rule=True))
    assert calc(width=60,depth=110,shape="rectangular",apply=True,setbacks=s).calculations["setback_footprint"].value==4000


def test_coverage_controls_when_coverage_footprint_is_smaller():
    s=SetbackInputs(front_ft=numeric(0,rule=True),rear_ft=numeric(0,rule=True),side_left_ft=numeric(0,rule=True),side_right_ft=numeric(0,rule=True))
    assert calc(width=100,depth=100,shape="rectangular",apply=True,setbacks=s).calculations["buildable_footprint"].controlling_constraint=="Lot coverage"


def test_setbacks_control_when_setback_envelope_is_smaller():
    s=SetbackInputs(front_ft=numeric(10,rule=True),rear_ft=numeric(20,rule=True),side_left_ft=numeric(5,rule=True),side_right_ft=numeric(5,rule=True))
    assert calc(width=60,depth=110,shape="rectangular",apply=True,setbacks=s).calculations["buildable_footprint"].controlling_constraint=="Setbacks"


def test_incomplete_setbacks_do_not_create_fake_envelope(): assert calc(width=60,depth=110,shape="rectangular",apply=True).calculations["setback_footprint"].value is None
def test_irregular_parcel_requires_review_for_rectangular_envelope(): assert calc(width=60,depth=110,shape="irregular",apply=True).calculations["setback_footprint"].status is ScenarioCalculationStatus.REQUIRES_REVIEW
def test_negative_buildable_dimension_returns_requires_review():
    s=SetbackInputs(front_ft=numeric(6,rule=True),rear_ft=numeric(6,rule=True),side_left_ft=numeric(6,rule=True),side_right_ft=numeric(6,rule=True))
    assert calc(width=10,depth=10,shape="rectangular",apply=True,setbacks=s).calculations["setback_footprint"].status is ScenarioCalculationStatus.REQUIRES_REVIEW


def test_scenario_stories_cannot_be_reported_compliant_above_max_stories():
    result=calc(scenario_stories=numeric(6))
    assert "exceeds maximum stories" in " ".join(result.calculations["story_gfa"].warnings)


def test_height_check_uses_user_floor_to_floor_assumption(): assert calc(floor_height=numeric(11)).calculations["height_check"].value==55
def test_missing_floor_to_floor_height_requires_user_assumption(): assert calc().calculations["height_check"].status is ScenarioCalculationStatus.BLOCKED
def test_max_height_is_not_converted_to_stories_without_assumption(): assert calc(stories=None).calculations["story_gfa"].value is None
def test_regulatory_parking_ratio_is_distinct_from_user_parking_assumption():
    result=calc(parking=1.25,parking_basis="spaces_per_unit",parking_assumption=numeric(1))
    assert result.calculations["required_parking"].value==37 and result.calculations["scenario_parking"].value==29
def test_user_parking_assumption_does_not_override_regulatory_requirement():
    result=calc(parking=2,parking_basis="spaces_per_unit",parking_assumption=numeric(0))
    assert result.calculations["required_parking"].value==58
def test_nonresidential_parking_requires_correct_basis():
    assert calc(parking=1,parking_basis="spaces_per_1000_nonresidential_sqft").calculations["required_parking"].status is ScenarioCalculationStatus.REQUIRES_REVIEW
def test_open_space_percent_of_lot(): assert calc(open_space=10,open_basis="percent_of_lot").calculations["required_open_space"].value==660
def test_open_space_sqft_per_unit(): assert calc(open_space=100,open_basis="sqft_per_unit").calculations["required_open_space"].value==2900
def test_unknown_open_space_basis_requires_review(): assert calc(open_space=10).calculations["required_open_space"].status is ScenarioCalculationStatus.REQUIRES_REVIEW


def test_example_6600_sqft_five_story_scenario():
    result=calc()
    assert result.calculations["coverage_footprint"].value==5610
    assert result.calculations["story_gfa"].value==28050
    assert result.calculations["residential_gross_area"].value==28050
    assert result.calculations["net_residential_area"].value==22440
    assert result.calculations["area_units"].raw_value==D("29.92")
    assert result.calculations["estimated_units"].value==29
    assert result.disclaimer=="This is a planning estimate, not an approved unit count."
