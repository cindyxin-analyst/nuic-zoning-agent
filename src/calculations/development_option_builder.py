from __future__ import annotations

from decimal import Decimal, ROUND_FLOOR

from src.schemas.development_options import (
    DevelopmentOptionPolicy,
    DevelopmentOptionType,
)
from src.schemas.development_scenario import (
    DevelopmentScenarioAssumptions,
    DevelopmentScenarioInputs,
    ScenarioInputOrigin,
    ScenarioInputStatus,
    ScenarioNumericInput,
)


D = Decimal

DEVELOPMENT_OPTION_POLICIES = {
    DevelopmentOptionType.CONSERVATIVE: DevelopmentOptionPolicy(
        option_type=DevelopmentOptionType.CONSERVATIVE,
        story_strategy="one_to_two_stories_below_verified_maximum",
        planning_efficiency_low_pct=D("72"),
        planning_efficiency_high_pct=D("76"),
        average_unit_size_low_sqft=D("850"),
        average_unit_size_high_sqft=D("900"),
        footprint_factor_low_pct=D("80"),
        footprint_factor_high_pct=D("90"),
        parking_spaces_per_unit=D("1.0"),
        floor_to_floor_height_ft=D("10"),
        allow_verified_maximum_stories=True,
        allow_exceed_verified_stories=False,
        requires_legal_pathway_for_extra_intensity=False,
    ),
    DevelopmentOptionType.MAXIMUM_BY_RIGHT: DevelopmentOptionPolicy(
        option_type=DevelopmentOptionType.MAXIMUM_BY_RIGHT,
        story_strategy="verified_maximum",
        planning_efficiency_low_pct=D("78"),
        planning_efficiency_high_pct=D("82"),
        average_unit_size_low_sqft=D("700"),
        average_unit_size_high_sqft=D("750"),
        footprint_factor_low_pct=D("100"),
        footprint_factor_high_pct=D("100"),
        parking_spaces_per_unit=D("1.0"),
        floor_to_floor_height_ft=D("10"),
        allow_verified_maximum_stories=True,
        allow_exceed_verified_stories=False,
        requires_legal_pathway_for_extra_intensity=False,
    ),
    DevelopmentOptionType.UPSIDE: DevelopmentOptionPolicy(
        option_type=DevelopmentOptionType.UPSIDE,
        story_strategy="only_source_supported_extra_intensity",
        planning_efficiency_low_pct=D("80"),
        planning_efficiency_high_pct=D("84"),
        average_unit_size_low_sqft=D("650"),
        average_unit_size_high_sqft=D("700"),
        footprint_factor_low_pct=D("100"),
        footprint_factor_high_pct=D("100"),
        parking_spaces_per_unit=D("1.0"),
        floor_to_floor_height_ft=D("10"),
        allow_verified_maximum_stories=True,
        allow_exceed_verified_stories=True,
        requires_legal_pathway_for_extra_intensity=True,
    ),
}

UNRESOLVED_FOOTPRINT_DEFAULTS = {
    DevelopmentOptionType.CONSERVATIVE: (D("30"), D("40")),
    DevelopmentOptionType.MAXIMUM_BY_RIGHT: (D("40"), D("50")),
    DevelopmentOptionType.UPSIDE: (D("50"), D("60")),
}


def planning_input(value: Decimal, units: str, note: str) -> ScenarioNumericInput:
    return ScenarioNumericInput(
        value=value,
        units=units,
        status=ScenarioInputStatus.USER_ASSUMPTION,
        origin=ScenarioInputOrigin.USER_ASSUMPTION,
        note=note,
    )


def story_bounds(
    *,
    option_type: DevelopmentOptionType,
    verified_max_stories: int,
    verified_max_height_ft: Decimal | None,
    floor_to_floor_height_ft: Decimal,
    allow_extra_story: bool = False,
) -> tuple[int, int]:
    height_limited = (
        int(
            (verified_max_height_ft / floor_to_floor_height_ft).to_integral_value(
                rounding=ROUND_FLOOR
            )
        )
        if verified_max_height_ft is not None
        else verified_max_stories
    )
    compliant_max = max(1, min(verified_max_stories, height_limited))
    if option_type is DevelopmentOptionType.CONSERVATIVE:
        if compliant_max >= 4:
            return max(1, compliant_max - 2), compliant_max - 1
        if compliant_max >= 2:
            return compliant_max - 1, compliant_max
        return 1, 1
    if option_type is DevelopmentOptionType.UPSIDE and allow_extra_story:
        return compliant_max + 1, compliant_max + 1
    return compliant_max, compliant_max


def build_option_assumptions(
    *,
    base_inputs: DevelopmentScenarioInputs,
    option_type: DevelopmentOptionType,
    boundary: str,
    verified_footprint_sqft: Decimal | None,
    story_range: tuple[int, int],
) -> DevelopmentScenarioAssumptions:
    policy = DEVELOPMENT_OPTION_POLICIES[option_type]
    low = boundary == "lower"
    stories = story_range[0] if low else story_range[1]
    efficiency = (
        policy.planning_efficiency_low_pct
        if low else policy.planning_efficiency_high_pct
    )
    # Larger units reduce lower-bound intensity; smaller units increase upper.
    unit_size = (
        policy.average_unit_size_high_sqft
        if low else policy.average_unit_size_low_sqft
    )
    factor = (
        policy.footprint_factor_low_pct
        if low else policy.footprint_factor_high_pct
    )
    updates = {
        "scenario_stories": planning_input(
            D(stories), "stories", f"{option_type.value} planning story assumption."
        ),
        "planning_efficiency_pct": planning_input(
            efficiency, "%", f"{option_type.value} planning efficiency assumption."
        ),
        "average_unit_size_sqft": planning_input(
            unit_size, "sqft/unit", f"{option_type.value} average unit-size assumption."
        ),
        "ground_floor_nonresidential_sqft": planning_input(
            D("0"), "sqft", "No ground-floor nonresidential deduction assumed."
        ),
        "parking_area_sqft": planning_input(
            D("0"), "sqft", "No parking-area deduction assumed."
        ),
        "other_nonresidential_sqft": planning_input(
            D("0"), "sqft", "No other nonresidential deduction assumed."
        ),
        "parking_spaces_per_unit": planning_input(
            policy.parking_spaces_per_unit or D("1"),
            "spaces/unit",
            "Scenario parking supply assumption; not a regulatory requirement.",
        ),
        "average_floor_to_floor_height_ft": planning_input(
            policy.floor_to_floor_height_ft or D("10"),
            "ft/story",
            "Planning floor-to-floor height assumption.",
        ),
        "apply_rectangular_setback_estimate": True,
        "assumed_average_floor_plate_sqft": None,
        "assumed_floor_plate_pct_of_lot": None,
    }
    if verified_footprint_sqft is not None and factor is not None:
        if factor < D("100"):
            updates["assumed_average_floor_plate_sqft"] = planning_input(
                verified_footprint_sqft * factor / D("100"),
                "sqft",
                f"Planning floor plate at {factor}% of the verified footprint maximum.",
            )
    else:
        percent = UNRESOLVED_FOOTPRINT_DEFAULTS[option_type][0 if low else 1]
        updates["assumed_floor_plate_pct_of_lot"] = planning_input(
            percent,
            "%",
            "Configurable planning floor-plate percentage because a verified "
            "geometry-controlled footprint is unavailable.",
        )
    return base_inputs.assumptions.model_copy(update=updates)
