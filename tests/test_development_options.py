from decimal import Decimal

from src.calculations.development_option_builder import (
    DEVELOPMENT_OPTION_POLICIES,
    story_bounds,
)
from src.schemas.development_options import (
    DevelopmentOptionStatus,
    DevelopmentOptionType,
    UpsideLegalPathwayStatus,
)
from src.schemas.development_scenario import ScenarioCalculationStatus
from src.services.development_options_service import (
    build_development_options,
    determine_development_option_status,
)
from tests.test_phase19_1_regulatory_propagation import _build


def result():
    analysis = _build()
    return build_development_options(
        scenario_inputs=analysis.scenario_inputs,
        normalized_address=analysis.property_summary.normalized_address,
    )


def options(value=None):
    value = value or result()
    return (value.conservative, value.maximum_by_right, value.upside)


def test_always_returns_three_development_options():
    assert len(options()) == 3


def test_each_option_has_status():
    assert all(item.status for item in options())


def test_each_option_has_assumptions():
    assert all(item.assumptions is not None for item in options())


def test_options_share_same_verified_rule_catalog():
    value = result()
    assert all(
        item.verified_inputs == value.shared_verified_inputs for item in options(value)
    )


def test_conservative_uses_lower_story_intensity():
    value = result()
    assert value.conservative.story_range[1] < value.maximum_by_right.story_range[1]


def test_conservative_never_exceeds_verified_story_limit():
    assert result().conservative.story_range[1] <= 6


def test_conservative_never_exceeds_verified_height_limit():
    assert (
        result().conservative.upper_result.calculations["height_check"].value <= 65
    )


def test_conservative_uses_larger_average_units():
    value = result()
    assert value.conservative.average_unit_size_range_sqft[0] > value.maximum_by_right.average_unit_size_range_sqft[0]


def test_conservative_uses_lower_efficiency():
    conservative = DEVELOPMENT_OPTION_POLICIES[DevelopmentOptionType.CONSERVATIVE]
    maximum = DEVELOPMENT_OPTION_POLICIES[DevelopmentOptionType.MAXIMUM_BY_RIGHT]
    assert conservative.planning_efficiency_high_pct < maximum.planning_efficiency_low_pct


def test_conservative_uses_smaller_footprint():
    value = result()
    assert value.conservative.footprint_range_sqft[1] <= value.maximum_by_right.footprint_range_sqft[1]


def test_conservative_is_not_automatically_by_right():
    assert result().conservative.status is DevelopmentOptionStatus.REQUIRES_VERIFICATION


def test_maximum_option_uses_verified_max_stories():
    assert result().maximum_by_right.story_range == (6, 6)


def test_maximum_option_does_not_assume_variance():
    assert not result().maximum_by_right.exceeds_verified_limits


def test_maximum_option_respects_verified_height_limit():
    option = result().maximum_by_right
    assert option.upper_result.calculations["height_check"].value <= 65


def test_maximum_option_respects_far_and_density_not_applicable():
    option = result().maximum_by_right.upper_result
    assert option.calculations["far_gfa_cap"].status is ScenarioCalculationStatus.NOT_APPLICABLE
    assert option.calculations["density_units"].status is ScenarioCalculationStatus.NOT_APPLICABLE


def test_maximum_option_is_not_by_right_with_assumption_footprint():
    assert result().maximum_by_right.status is not DevelopmentOptionStatus.BY_RIGHT


def test_by_right_requires_all_controlling_inputs_verified():
    analysis = _build(coverage=True)
    option = build_development_options(scenario_inputs=analysis.scenario_inputs)
    assert option.maximum_by_right.status is not DevelopmentOptionStatus.BY_RIGHT


def test_upside_does_not_invent_extra_stories():
    assert result().upside.story_range == (6, 6)


def test_upside_is_unsupported_without_legal_pathway():
    assert result().upside.status is DevelopmentOptionStatus.UNSUPPORTED_NOT_RECOMMENDED


def test_upside_is_variance_likely_when_exceeding_story_limit():
    analysis = _build()
    value = build_development_options(
        scenario_inputs=analysis.scenario_inputs,
        legal_pathway_findings=[{"finding": "A variance may be requested."}],
    )
    assert value.upside.status is DevelopmentOptionStatus.VARIANCE_LIKELY
    assert value.upside.exceeds_verified_limits


def test_upside_is_never_silently_by_right():
    assert result().upside.status is not DevelopmentOptionStatus.BY_RIGHT


def test_option_range_is_ordered_low_to_high():
    for option in options():
        for value in (
            option.footprint_range_sqft, option.gross_floor_area_range_sqft,
            option.net_residential_area_range_sqft, option.unit_range,
        ):
            assert value is None or value[0] <= value[1]


def test_option_range_is_not_invented_when_blocked():
    assert result().upside.unit_range is None


def test_lower_assumptions_produce_lower_or_equal_intensity():
    for option in options()[:2]:
        assert option.lower_result.calculations["estimated_units"].value <= option.upper_result.calculations["estimated_units"].value


def test_status_engine_requires_verification_for_assumption_footprint():
    value = result()
    status = determine_development_option_status(
        option_type=DevelopmentOptionType.CONSERVATIVE,
        lower_result=value.conservative.lower_result,
        upper_result=value.conservative.upper_result,
        verified_rules=_build().scenario_inputs.rules,
        unresolved_items=[],
        exceeds_verified_limits=[],
        legal_pathway_status=UpsideLegalPathwayStatus.NOT_IDENTIFIED,
    )
    assert status is DevelopmentOptionStatus.REQUIRES_VERIFICATION


def test_story_policy_observes_height_limit():
    assert story_bounds(
        option_type=DevelopmentOptionType.MAXIMUM_BY_RIGHT,
        verified_max_stories=6,
        verified_max_height_ft=Decimal("55"),
        floor_to_floor_height_ft=Decimal("10"),
    ) == (5, 5)
