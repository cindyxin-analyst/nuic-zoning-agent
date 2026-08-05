from __future__ import annotations

from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP

from src.schemas.development_scenario import (
    DevelopmentScenarioInputs,
    DevelopmentScenarioResult,
    EligibilityCheckResult,
    FootprintCalculationMode,
    LotEligibilityResult,
    ScenarioCalculationResult,
    ScenarioCalculationStatus,
    ScenarioInputOrigin,
    ScenarioInputStatus,
    ScenarioNumericInput,
)

D = Decimal
NON_BLOCKING_RULE_ABSENCE = {
    ScenarioInputStatus.NOT_APPLICABLE,
    ScenarioInputStatus.NOT_SEPARATELY_REGULATED,
}


def _usable(value: ScenarioNumericInput | None) -> bool:
    return bool(value and value.value is not None and value.status in {ScenarioInputStatus.VERIFIED, ScenarioInputStatus.USER_ASSUMPTION})


def _validate(inputs: DevelopmentScenarioInputs) -> None:
    positives = {
        "lot_area_sqft": inputs.parcel.lot_area_sqft,
        "lot_width_ft": inputs.parcel.lot_width_ft,
        "lot_depth_ft": inputs.parcel.lot_depth_ft,
        "max_stories": inputs.rules.max_stories,
        "max_height_ft": inputs.rules.max_height_ft,
        "far": inputs.rules.far,
        "planning_efficiency_pct": inputs.assumptions.planning_efficiency_pct,
        "average_unit_size_sqft": inputs.assumptions.average_unit_size_sqft,
        "scenario_stories": inputs.assumptions.scenario_stories,
        "average_floor_to_floor_height_ft": inputs.assumptions.average_floor_to_floor_height_ft,
        "assumed_average_floor_plate_sqft": inputs.assumptions.assumed_average_floor_plate_sqft,
    }
    for name, item in positives.items():
        if item and item.value is not None and item.value <= 0:
            raise ValueError(f"{name} must be greater than 0")
    percentages = {
        "max_lot_coverage_pct": inputs.rules.max_lot_coverage_pct,
        "planning_efficiency_pct": inputs.assumptions.planning_efficiency_pct,
        "assumed_floor_plate_pct_of_lot": inputs.assumptions.assumed_floor_plate_pct_of_lot,
    }
    for name, item in percentages.items():
        if item and item.value is not None and not D("0") <= item.value <= D("100"):
            raise ValueError(f"{name} must be between 0 and 100")
    if (
        inputs.assumptions.assumed_floor_plate_pct_of_lot
        and inputs.assumptions.assumed_floor_plate_pct_of_lot.value is not None
        and inputs.assumptions.assumed_floor_plate_pct_of_lot.value <= 0
    ):
        raise ValueError("assumed_floor_plate_pct_of_lot must be greater than 0")
    if (
        _usable(inputs.assumptions.assumed_average_floor_plate_sqft)
        and _usable(inputs.parcel.lot_area_sqft)
        and inputs.assumptions.assumed_average_floor_plate_sqft.value
        > inputs.parcel.lot_area_sqft.value
    ):
        raise ValueError("assumed_average_floor_plate_sqft cannot exceed lot area")
    nonnegative = {
        "ground_floor_nonresidential_sqft": inputs.assumptions.ground_floor_nonresidential_sqft,
        "parking_area_sqft": inputs.assumptions.parking_area_sqft,
        "other_nonresidential_sqft": inputs.assumptions.other_nonresidential_sqft,
        "parking_spaces_per_unit": inputs.assumptions.parking_spaces_per_unit,
        "setback.front": inputs.rules.setbacks.front_ft,
        "setback.rear": inputs.rules.setbacks.rear_ft,
        "setback.side_left": inputs.rules.setbacks.side_left_ft,
        "setback.side_right": inputs.rules.setbacks.side_right_ft,
    }
    for name, item in nonnegative.items():
        if item and item.value is not None and item.value < 0:
            raise ValueError(f"{name} cannot be negative")


def _result(name: str, value=None, *, status=ScenarioCalculationStatus.CALCULATED, formula=None, inputs=(), origins=None, constraint=None, raw=None, rounding=None, missing=(), warnings=(), refs=(), units="sqft", basis=None, verification_needed=False):
    return ScenarioCalculationResult(
        name=name, value=value, raw_value=raw, units=units, status=status,
        formula=formula, input_names=list(inputs), input_origins=origins or {},
        controlling_constraint=constraint, rounding_method=rounding,
        missing_inputs=list(missing), warnings=list(warnings), source_refs=list(refs),
        basis=basis, verification_needed=verification_needed,
    )


def calculate_development_scenario(inputs: DevelopmentScenarioInputs) -> DevelopmentScenarioResult:
    """Pure Decimal dependency-graph calculator. Performs no I/O or retrieval."""
    _validate(inputs)
    p, r, a = inputs.parcel, inputs.rules, inputs.assumptions
    results: dict[str, ScenarioCalculationResult] = {}
    missing: list[str] = []

    def eligibility(actual, minimum) -> str:
        if minimum.status in NON_BLOCKING_RULE_ABSENCE:
            return "not_applicable"
        if not _usable(minimum) or not _usable(actual):
            return "requires_review"
        return "pass" if actual.value >= minimum.value else "fail"

    lot_area_status = eligibility(p.lot_area_sqft, r.minimum_lot_area_sqft)
    lot_width_status = eligibility(p.lot_width_ft, r.minimum_lot_width_ft)
    lot_depth_status = eligibility(p.lot_depth_ft, r.minimum_lot_depth_ft)
    eligibility_parts = (lot_area_status, lot_width_status, lot_depth_status)
    overall_eligibility = (
        "fail" if "fail" in eligibility_parts
        else "requires_review" if "requires_review" in eligibility_parts
        else "pass" if "pass" in eligibility_parts
        else "not_applicable"
    )
    eligibility_checks: dict[str, EligibilityCheckResult] = {}
    for key, name, actual, minimum in (
        ("lot_area", "Lot Area", p.lot_area_sqft, r.minimum_lot_area_sqft),
        ("lot_width", "Lot Width", p.lot_width_ft, r.minimum_lot_width_ft),
        ("lot_depth", "Lot Depth", p.lot_depth_ft, r.minimum_lot_depth_ft),
    ):
        status = eligibility(actual, minimum)
        reason = (
            f"Actual {name.casefold()} meets the verified minimum."
            if status == "pass"
            else f"Actual {name.casefold()} is below the verified minimum."
            if status == "fail"
            else f"Actual {name.casefold()} requires verification before eligibility can be determined."
            if not _usable(actual)
            else f"The verified {name.casefold()} requirement is unresolved."
        )
        eligibility_checks[key] = EligibilityCheckResult(
            name=name,
            status=status,
            actual_value=actual.value,
            required_value=minimum.value,
            units=actual.units or minimum.units,
            actual_label=f"Actual {name}",
            requirement_label=f"Minimum Required {name}",
            reason=reason,
            actual_source_refs=actual.source_refs,
            requirement_source_refs=minimum.source_refs,
        )

    if _usable(p.lot_area_sqft) and _usable(r.max_lot_coverage_pct):
        raw = p.lot_area_sqft.value * r.max_lot_coverage_pct.value / D("100")
        results["coverage_footprint"] = _result(
            "Coverage-Based Footprint", raw.quantize(D("1"), rounding=ROUND_HALF_UP),
            raw=raw, formula="lot_area_sqft * max_lot_coverage_pct / 100",
            inputs=("lot_area_sqft", "max_lot_coverage_pct"),
            origins={"lot_area_sqft": p.lot_area_sqft.origin, "max_lot_coverage_pct": r.max_lot_coverage_pct.origin},
            refs=r.max_lot_coverage_pct.source_refs,
        )
    elif r.max_lot_coverage_pct.status in NON_BLOCKING_RULE_ABSENCE:
        results["coverage_footprint"] = _result(
            "Coverage-Based Footprint",
            status=ScenarioCalculationStatus.NOT_APPLICABLE,
            missing=(),
            warnings=(
                "No percentage coverage cap was applied because coverage is not "
                "separately regulated by the verified governing provision.",
            ),
            refs=r.max_lot_coverage_pct.source_refs,
        )
    else:
        missing.append("max_lot_coverage_pct")
        results["coverage_footprint"] = _result("Coverage-Based Footprint", status=ScenarioCalculationStatus.BLOCKED, missing=("lot_area_sqft", "max_lot_coverage_pct"))

    setbacks = [r.setbacks.front_ft, r.setbacks.rear_ft, r.setbacks.side_left_ft, r.setbacks.side_right_ft]
    rectangular_safe = (
        a.apply_rectangular_setback_estimate
        and p.parcel_shape_status == "rectangular"
        and p.corner_lot_status is not True and p.through_lot_status is not True
        and all(_usable(item) for item in setbacks)
        and _usable(p.lot_width_ft) and _usable(p.lot_depth_ft)
    )
    if rectangular_safe:
        width = p.lot_width_ft.value - r.setbacks.side_left_ft.value - r.setbacks.side_right_ft.value
        available_depth = p.lot_depth_ft.value - r.setbacks.front_ft.value - r.setbacks.rear_ft.value
        depth = min(available_depth, r.max_building_depth_ft.value) if _usable(r.max_building_depth_ft) else available_depth
        if width <= 0 or depth <= 0:
            results["setback_footprint"] = _result("Setback-Based Footprint", status=ScenarioCalculationStatus.REQUIRES_REVIEW, warnings=("No positive rectangular setback envelope could be calculated.",))
        else:
            raw = width * depth
            results["setback_footprint"] = _result(
                "Geometry-Controlled Footprint", raw.quantize(D("1"), rounding=ROUND_HALF_UP),
                raw=raw, status=ScenarioCalculationStatus.VERIFIED_CALCULATION,
                formula="buildable width * min(setback-limited depth, verified maximum building depth when applicable)",
                inputs=("lot_width_ft","lot_depth_ft","front_setback_ft","rear_setback_ft","side_left_ft","side_right_ft"),
                refs=[ref for item in [*setbacks, r.max_building_depth_ft] for ref in item.source_refs],
                basis="Verified parcel dimensions and applicable envelope controls",
            )
    else:
        results["setback_footprint"] = _result("Setback-Based Footprint", status=ScenarioCalculationStatus.REQUIRES_REVIEW, missing=("complete verified setbacks and safe rectangular parcel assumption",), warnings=("A geometry-based building envelope is required." if p.parcel_shape_status != "rectangular" else "Rectangular setback estimate requires complete verified inputs and explicit user opt-in.",))
    results["geometry_controlled_footprint"] = results["setback_footprint"]

    usable_statuses = {
        ScenarioCalculationStatus.CALCULATED,
        ScenarioCalculationStatus.VERIFIED_CALCULATION,
        ScenarioCalculationStatus.ASSUMPTION_BASED_ESTIMATE,
        ScenarioCalculationStatus.NONCOMPLIANT_SCENARIO,
    }
    verified_candidates = [
        (key, results[key]) for key in ("geometry_controlled_footprint", "coverage_footprint")
        if results[key].status in {
            ScenarioCalculationStatus.CALCULATED,
            ScenarioCalculationStatus.VERIFIED_CALCULATION,
        }
    ]
    assumed_value = None
    assumed_basis = None
    if _usable(a.assumed_average_floor_plate_sqft):
        assumed_value = a.assumed_average_floor_plate_sqft.value
        assumed_basis = "User-assumed average floor plate"
    elif _usable(a.assumed_floor_plate_pct_of_lot) and _usable(p.lot_area_sqft):
        assumed_value = p.lot_area_sqft.value * a.assumed_floor_plate_pct_of_lot.value / D("100")
        assumed_basis = "User-assumed floor plate percentage of lot"

    footprint_mode = FootprintCalculationMode.UNRESOLVED
    if verified_candidates:
        key, selected = min(verified_candidates, key=lambda item: item[1].raw_value)
        verified_limit = selected.raw_value
        exceeds_limit = assumed_value is not None and assumed_value > verified_limit
        chosen = min(verified_limit, assumed_value) if assumed_value is not None else verified_limit
        uses_lower_assumption = (
            assumed_value is not None and assumed_value < verified_limit
        )
        footprint_mode = FootprintCalculationMode.GEOMETRY_CONTROLLED if key == "geometry_controlled_footprint" else FootprintCalculationMode.COVERAGE_CONTROLLED
        results["buildable_footprint"] = _result(
            "Estimated Buildable Footprint", chosen.quantize(D("1"), rounding=ROUND_HALF_UP),
            raw=chosen,
            status=(
                ScenarioCalculationStatus.NONCOMPLIANT_SCENARIO
                if exceeds_limit
                else ScenarioCalculationStatus.ASSUMPTION_BASED_ESTIMATE
                if uses_lower_assumption
                else selected.status
            ),
            formula="minimum of verified footprint controls and any user-entered scenario floor plate",
            constraint="Setbacks" if key == "geometry_controlled_footprint" else "Lot coverage",
            refs=selected.source_refs,
            warnings=(("The entered floor plate exceeds the verified envelope maximum.",) if exceeds_limit else ()),
            basis=(
                assumed_basis
                if uses_lower_assumption
                else selected.basis
                or (
                    "Verified geometry controls"
                    if key == "geometry_controlled_footprint"
                    else "Verified lot coverage"
                )
            ),
            verification_needed=exceeds_limit or uses_lower_assumption,
        )
    elif assumed_value is not None:
        footprint_mode = FootprintCalculationMode.USER_ASSUMED_FLOOR_PLATE
        results["buildable_footprint"] = _result(
            "Planning Footprint", assumed_value.quantize(D("1"), rounding=ROUND_HALF_UP),
            raw=assumed_value, status=ScenarioCalculationStatus.ASSUMPTION_BASED_ESTIMATE,
            formula="user-entered floor plate" if _usable(a.assumed_average_floor_plate_sqft) else "lot_area_sqft * assumed_floor_plate_pct_of_lot / 100",
            inputs=(("assumed_average_floor_plate_sqft",) if _usable(a.assumed_average_floor_plate_sqft) else ("lot_area_sqft","assumed_floor_plate_pct_of_lot")),
            origins={"planning_floor_plate": ScenarioInputOrigin.USER_ASSUMPTION},
            constraint="User planning assumption", basis=assumed_basis,
            verification_needed=True,
            warnings=("This scenario uses a user-assumed floor plate and is not a verified by-right development envelope.",),
        )
    else:
        results["buildable_footprint"] = _result("Estimated Buildable Footprint", status=ScenarioCalculationStatus.BLOCKED, missing=("calculable footprint constraint",))

    stories = a.scenario_stories if _usable(a.scenario_stories) else r.max_stories if _usable(r.max_stories) else None
    story_warning: list[str] = []
    if stories is r.max_stories and stories is not None:
        story_warning.append("Scenario stories derived from verified maximum stories.")
    if stories and _usable(r.max_stories) and stories.value > r.max_stories.value:
        story_warning.append("Scenario exceeds maximum stories.")
    story_status = (
        "requires_review" if stories is None or not _usable(r.max_stories)
        else "fail" if stories.value > r.max_stories.value
        else "pass"
    )
    eligibility_checks["stories"] = EligibilityCheckResult(
        name="Stories",
        status=story_status,
        actual_value=stories.value if stories else None,
        required_value=r.max_stories.value,
        units="stories",
        actual_label="Scenario Stories",
        requirement_label="Verified Maximum Stories",
        reason=(
            "Scenario stories exceed the verified maximum."
            if story_status == "fail"
            else "Scenario stories are within the verified maximum."
            if story_status == "pass"
            else "Scenario stories or the verified maximum require review."
        ),
        actual_source_refs=stories.source_refs if stories else [],
        requirement_source_refs=r.max_stories.source_refs,
    )
    if results["buildable_footprint"].status in usable_statuses and stories:
        tiers = [tier for tier in r.story_floor_plate_tiers if tier.min_story <= int(stories.value)]
        if (
            r.stepback_rules_present
            and footprint_mode is FootprintCalculationMode.GEOMETRY_CONTROLLED
            and not tiers
        ):
            results["story_gfa"] = _result(
                "Story-Based Gross Floor Area",
                status=ScenarioCalculationStatus.REQUIRES_REVIEW,
                missing=("structured story-level floor plates",),
                warnings=("Stepback rules exist but do not yet provide calculable floor plates.",),
            )
        elif tiers and all(_usable(tier.floor_plate_sqft) for tier in tiers):
            raw = sum(
                tier.floor_plate_sqft.value
                * D(str(min(tier.max_story, int(stories.value)) - tier.min_story + 1))
                for tier in tiers
            )
            results["story_gfa"] = _result(
                "Story-Based Gross Floor Area", raw.quantize(D("1"), rounding=ROUND_HALF_UP),
                raw=raw, status=ScenarioCalculationStatus.VERIFIED_CALCULATION,
                formula="sum(story-tier floor plate * applicable story count)",
                inputs=("story_floor_plate_tiers","scenario_stories"),
                refs=[ref for tier in tiers for ref in tier.floor_plate_sqft.source_refs],
                basis="Verified story-level floor plates",
            )
        else:
            raw = results["buildable_footprint"].raw_value * stories.value
            results["story_gfa"] = _result(
                "Story-Based Gross Floor Area", raw.quantize(D("1"), rounding=ROUND_HALF_UP),
                raw=raw, status=results["buildable_footprint"].status,
                formula="buildable_footprint * scenario_stories",
                inputs=("buildable_footprint","scenario_stories"),
                origins={"scenario_stories": stories.origin},
                refs=[*results["buildable_footprint"].source_refs, *stories.source_refs],
                warnings=[*story_warning, *results["buildable_footprint"].warnings],
                basis=results["buildable_footprint"].basis,
                verification_needed=results["buildable_footprint"].verification_needed,
            )
        if story_status == "fail" and results["story_gfa"].value is not None:
            results["story_gfa"] = results["story_gfa"].model_copy(
                update={
                    "status": ScenarioCalculationStatus.NONCOMPLIANT_SCENARIO,
                    "verification_needed": True,
                }
            )
    else:
        results["story_gfa"] = _result("Story-Based Gross Floor Area", status=ScenarioCalculationStatus.BLOCKED, missing=("buildable_footprint","scenario_stories"))

    if _usable(p.lot_area_sqft) and _usable(r.far):
        raw = p.lot_area_sqft.value * r.far.value
        results["far_gfa_cap"] = _result("FAR-Based Maximum Gross Floor Area", raw.quantize(D("1"), rounding=ROUND_HALF_UP), raw=raw, formula="lot_area_sqft * FAR", inputs=("lot_area_sqft","far"), origins={"lot_area_sqft": p.lot_area_sqft.origin, "far": r.far.origin}, refs=r.far.source_refs)
    elif r.far.status in NON_BLOCKING_RULE_ABSENCE:
        results["far_gfa_cap"] = _result(
            "FAR-Based Maximum Gross Floor Area",
            status=ScenarioCalculationStatus.NOT_APPLICABLE,
            missing=(),
            warnings=(
                "No FAR cap was applied because FAR is not regulated by the verified governing provision.",
                "Other design, envelope, open-space, stepback, or review requirements may still limit floor area.",
            ),
            refs=r.far.source_refs,
        )
    else:
        results["far_gfa_cap"] = _result("FAR-Based Maximum Gross Floor Area", status=ScenarioCalculationStatus.BLOCKED, missing=("verified FAR",))
    gfa_candidates = [(key, results[key]) for key in ("story_gfa","far_gfa_cap") if results[key].status in usable_statuses]
    if gfa_candidates:
        key, selected = min(gfa_candidates, key=lambda item: item[1].raw_value)
        constraint = "FAR" if key == "far_gfa_cap" else "Footprint × stories"
        no_far = r.far.status in NON_BLOCKING_RULE_ABSENCE
        results["gross_floor_area"] = _result("Estimated Gross Floor Area", selected.value, raw=selected.raw_value, status=selected.status, formula="min(story GFA, FAR cap) when both available", inputs=("story_gfa", "far_gfa_cap"), constraint=constraint, refs=[ref for _, item in gfa_candidates for ref in item.source_refs], warnings=(() if len(gfa_candidates)==2 else ("No FAR cap was applied because FAR is not regulated by the verified governing provision.",) if no_far else ("FAR constraint was not evaluated.",)), basis=selected.basis, verification_needed=selected.verification_needed)
    else:
        results["gross_floor_area"] = _result("Estimated Gross Floor Area", status=ScenarioCalculationStatus.BLOCKED)

    deductions = [a.ground_floor_nonresidential_sqft, a.parking_area_sqft, a.other_nonresidential_sqft]
    if results["gross_floor_area"].status in usable_statuses and _usable(a.ground_floor_nonresidential_sqft):
        deduction = sum((item.value for item in deductions if _usable(item)), D("0"))
        raw = results["gross_floor_area"].raw_value - deduction
        if raw < 0:
            raise ValueError("nonresidential and parking deductions exceed gross floor area")
        warnings = []
        if not _usable(a.parking_area_sqft): warnings.append("No parking-area deduction was included.")
        if not _usable(a.other_nonresidential_sqft): warnings.append("No other nonresidential-area deduction was included.")
        results["residential_gross_area"] = _result("Residential Gross Area", raw.quantize(D("1"), rounding=ROUND_HALF_UP), raw=raw, status=results["gross_floor_area"].status, formula="GFA - ground floor nonresidential - parking area - other nonresidential", inputs=("gross_floor_area","ground_floor_nonresidential_sqft","parking_area_sqft","other_nonresidential_sqft"), origins={name: ScenarioInputOrigin.USER_ASSUMPTION for name in ("ground_floor_nonresidential_sqft","parking_area_sqft","other_nonresidential_sqft")}, refs=results["gross_floor_area"].source_refs, warnings=warnings, basis=results["gross_floor_area"].basis, verification_needed=results["gross_floor_area"].verification_needed)
    else:
        results["residential_gross_area"] = _result("Residential Gross Area", status=ScenarioCalculationStatus.BLOCKED, missing=("gross_floor_area","ground_floor_nonresidential_sqft"))

    if results["residential_gross_area"].status in usable_statuses and _usable(a.planning_efficiency_pct):
        raw = results["residential_gross_area"].raw_value * a.planning_efficiency_pct.value / D("100")
        results["net_residential_area"] = _result("Net Residential Area", raw.quantize(D("1"), rounding=ROUND_HALF_UP), raw=raw, status=results["residential_gross_area"].status, formula="residential_gross_area * planning_efficiency_pct / 100", inputs=("residential_gross_area","planning_efficiency_pct"), origins={"planning_efficiency_pct": ScenarioInputOrigin.USER_ASSUMPTION}, refs=results["residential_gross_area"].source_refs, basis=results["residential_gross_area"].basis, verification_needed=results["residential_gross_area"].verification_needed)
    else:
        results["net_residential_area"] = _result("Net Residential Area", status=ScenarioCalculationStatus.BLOCKED, missing=("planning_efficiency_pct user assumption",))

    if results["net_residential_area"].status in usable_statuses and _usable(a.average_unit_size_sqft):
        raw = results["net_residential_area"].raw_value / a.average_unit_size_sqft.value
        units = int(raw.quantize(D("1"), rounding=ROUND_FLOOR))
        results["area_units"] = _result("Area-Based Unit Estimate", units, raw=raw, status=results["net_residential_area"].status, units="units", formula="net_residential_area / average_unit_size", inputs=("net_residential_area","average_unit_size_sqft"), rounding="floor", origins={"average_unit_size_sqft": ScenarioInputOrigin.USER_ASSUMPTION}, refs=results["net_residential_area"].source_refs, basis=results["net_residential_area"].basis, verification_needed=results["net_residential_area"].verification_needed)
    else:
        results["area_units"] = _result("Area-Based Unit Estimate", status=ScenarioCalculationStatus.BLOCKED, units="units", missing=("average_unit_size_sqft user assumption",))

    density_cap = None
    if r.density_limit.status is ScenarioInputStatus.VERIFIED and r.density_limit.rate is not None and _usable(p.lot_area_sqft) and r.density_limit.basis != "unknown":
        rate = r.density_limit.rate
        density_cap = {
            "units_per_acre": p.lot_area_sqft.value / D("43560") * rate,
            "units_per_1000_sqft": p.lot_area_sqft.value / D("1000") * rate,
            "absolute_units": rate,
            "lot_area_per_unit_sqft": p.lot_area_sqft.value / rate,
        }[r.density_limit.basis]
        cap = int(density_cap.quantize(D("1"), rounding=ROUND_FLOOR))
        results["density_units"] = _result("Density-Based Unit Cap", cap, raw=density_cap, units="units", formula=f"density formula: {r.density_limit.basis}", inputs=("lot_area_sqft","density_limit"), rounding="floor", refs=r.density_limit.source_refs)
    elif r.density_limit.status in NON_BLOCKING_RULE_ABSENCE:
        results["density_units"] = _result(
            "Density-Based Unit Cap",
            status=ScenarioCalculationStatus.NOT_APPLICABLE,
            units="units",
            warnings=("No density-derived cap was applied because density is not regulated by the verified governing provision.",),
            refs=r.density_limit.source_refs,
        )
    else:
        results["density_units"] = _result("Density-Based Unit Cap", status=ScenarioCalculationStatus.BLOCKED, units="units", missing=("verified density rule with known basis",))
    unit_candidates = [(key, results[key]) for key in ("area_units","density_units") if results[key].status in usable_statuses]
    if unit_candidates:
        key, selected = min(unit_candidates, key=lambda item: item[1].value)
        no_density = r.density_limit.status in NON_BLOCKING_RULE_ABSENCE
        results["estimated_units"] = _result("Estimated Unit Count", selected.value, raw=selected.raw_value, status=selected.status, units="units", formula="min(area-based units, density cap) when both available", inputs=("area_units","density_units"), constraint="Density" if key=="density_units" else "Net area and average unit size", rounding="floor", refs=[ref for _, item in unit_candidates for ref in item.source_refs], warnings=(() if len(unit_candidates)==2 else ("No density cap was applied because density is not regulated by the verified governing provision.",) if no_density else ("Density constraint was not evaluated.",)), basis=selected.basis, verification_needed=selected.verification_needed)
    else:
        results["estimated_units"] = _result("Estimated Unit Count", status=ScenarioCalculationStatus.BLOCKED, units="units")

    if results["estimated_units"].status in usable_statuses and r.parking_ratio.status is ScenarioInputStatus.VERIFIED and r.parking_ratio.rate is not None:
        if r.parking_ratio.basis == "spaces_per_unit":
            raw = D(results["estimated_units"].value) * r.parking_ratio.rate
        elif r.parking_ratio.basis == "absolute_spaces":
            raw = r.parking_ratio.rate
        else:
            raw = None
        results["required_parking"] = _result("Required Parking", int(raw.quantize(D("1"), rounding=ROUND_CEILING)), raw=raw, units="spaces", formula=f"parking formula: {r.parking_ratio.basis}", inputs=("estimated_units","parking_ratio"), rounding="ceiling", refs=r.parking_ratio.source_refs) if raw is not None else _result("Required Parking", status=ScenarioCalculationStatus.REQUIRES_REVIEW, units="spaces", missing=("parking use/basis calculation",))
    else:
        results["required_parking"] = _result("Required Parking", status=ScenarioCalculationStatus.BLOCKED, units="spaces", missing=("verified parking ratio",))
    if results["estimated_units"].status in usable_statuses and _usable(a.parking_spaces_per_unit):
        raw = D(results["estimated_units"].value) * a.parking_spaces_per_unit.value
        results["scenario_parking"] = _result("Scenario Parking Supply Target", int(raw.quantize(D("1"), rounding=ROUND_CEILING)), raw=raw, units="spaces", formula="estimated_units * assumed parking spaces per unit", inputs=("estimated_units","parking_spaces_per_unit"), rounding="ceiling", origins={"parking_spaces_per_unit": ScenarioInputOrigin.USER_ASSUMPTION}, refs=results["estimated_units"].source_refs)
    else:
        results["scenario_parking"] = _result("Scenario Parking Supply Target", status=ScenarioCalculationStatus.NOT_APPLICABLE, units="spaces")

    os_rule = r.open_space_requirement
    os_raw = None
    if os_rule.status is ScenarioInputStatus.VERIFIED and os_rule.rate is not None:
        if os_rule.basis == "percent_of_lot" and _usable(p.lot_area_sqft): os_raw = p.lot_area_sqft.value * os_rule.rate / D("100")
        elif os_rule.basis == "percent_of_gross_floor_area" and results["gross_floor_area"].raw_value is not None: os_raw = results["gross_floor_area"].raw_value * os_rule.rate / D("100")
        elif os_rule.basis == "sqft_per_unit" and results["estimated_units"].value is not None: os_raw = D(results["estimated_units"].value) * os_rule.rate
        elif os_rule.basis == "absolute_sqft": os_raw = os_rule.rate
    results["required_open_space"] = _result("Required Open Space", os_raw.quantize(D("1"), rounding=ROUND_CEILING), raw=os_raw, formula=f"open-space formula: {os_rule.basis}", inputs=("open_space_requirement",), rounding="ceiling", refs=os_rule.source_refs) if os_raw is not None else _result("Required Open Space", status=ScenarioCalculationStatus.REQUIRES_REVIEW, missing=("verified open-space requirement with calculable basis",))

    if stories and _usable(a.average_floor_to_floor_height_ft):
        raw = stories.value * a.average_floor_to_floor_height_ft.value
        warnings = ["Floor-to-floor height is a user planning assumption."]
        if _usable(r.max_height_ft) and raw > r.max_height_ft.value: warnings.append("Scenario exceeds maximum height.")
        height_exceeds = _usable(r.max_height_ft) and raw > r.max_height_ft.value
        results["height_check"] = _result("Estimated Scenario Height", raw, raw=raw, status=ScenarioCalculationStatus.NONCOMPLIANT_SCENARIO if height_exceeds else ScenarioCalculationStatus.CALCULATED, units="ft", formula="scenario stories * assumed floor-to-floor height", inputs=("scenario_stories","average_floor_to_floor_height_ft","max_height_ft"), origins={"scenario_stories": stories.origin, "average_floor_to_floor_height_ft": ScenarioInputOrigin.USER_ASSUMPTION}, refs=[*stories.source_refs, *r.max_height_ft.source_refs], warnings=warnings, verification_needed=height_exceeds)
        height_status = (
            "requires_review" if not _usable(r.max_height_ft)
            else "fail" if raw > r.max_height_ft.value
            else "pass"
        )
        eligibility_checks["height"] = EligibilityCheckResult(
            name="Height",
            status=height_status,
            actual_value=raw,
            required_value=r.max_height_ft.value,
            units="ft",
            actual_label="Scenario Estimated Height",
            requirement_label="Verified Maximum Height",
            reason=(
                "Scenario estimate exceeds the verified maximum height."
                if height_status == "fail"
                else "Scenario estimate is within the verified maximum height. "
                "The estimate uses a user-assumed floor-to-floor height."
                if height_status == "pass"
                else "A verified maximum height is unavailable; the scenario estimate uses a user assumption."
            ),
            actual_source_refs=[],
            requirement_source_refs=r.max_height_ft.source_refs,
        )
    else:
        results["height_check"] = _result("Estimated Scenario Height", status=ScenarioCalculationStatus.BLOCKED, units="ft", missing=("average_floor_to_floor_height_ft user assumption",))
        eligibility_checks["height"] = EligibilityCheckResult(
            name="Height",
            status="requires_review",
            actual_value=None,
            required_value=r.max_height_ft.value,
            units="ft",
            actual_label="Scenario Estimated Height",
            requirement_label="Verified Maximum Height",
            reason="A floor-to-floor user assumption is required to estimate scenario height.",
            requirement_source_refs=r.max_height_ft.source_refs,
        )

    eligibility_checks["building_form"] = EligibilityCheckResult(
        name="Building Form",
        status=(
            "requires_review"
            if r.building_type.status is ScenarioInputStatus.VERIFIED
            else "not_applicable"
            if r.building_type.status in NON_BLOCKING_RULE_ABSENCE
            else "requires_review"
        ),
        actual_value=None,
        required_value=r.building_type.value,
        units=None,
        actual_label="Proposed Building Form",
        requirement_label="Verified Building Form Condition",
        reason=(
            f"{r.building_type.value} Requires architect/planner design review."
            if r.building_type.status is ScenarioInputStatus.VERIFIED
            else "The governing building-form condition requires review."
        ),
        requirement_source_refs=r.building_type.source_refs,
    )

    calculated = sum(item.status in usable_statuses for item in results.values())
    overall = ScenarioCalculationStatus.CALCULATED if calculated == len(results) else ScenarioCalculationStatus.PARTIALLY_CALCULATED if calculated else ScenarioCalculationStatus.BLOCKED
    return DevelopmentScenarioResult(
        status=overall, calculations=results,
        footprint_calculation_mode=footprint_mode,
        constraints={
            "footprint": results["buildable_footprint"].controlling_constraint or "Requires review",
            "gross_floor_area": results["gross_floor_area"].controlling_constraint or "Requires review",
            "unit_count": results["estimated_units"].controlling_constraint or "Requires review",
            "height": results["height_check"].status.value,
            "parking": results["required_parking"].status.value,
            "open_space": results["required_open_space"].status.value,
            "building_type": (
                r.building_type.value
                if r.building_type.status is ScenarioInputStatus.VERIFIED
                else r.building_type.status.value
            ),
        },
        lot_eligibility=LotEligibilityResult(
            lot_area_status=lot_area_status,
            lot_width_status=lot_width_status,
            lot_depth_status=lot_depth_status,
            overall_status=overall_eligibility,
            checks=eligibility_checks,
        ),
        missing_inputs=sorted(set(missing + [name for item in results.values() for name in item.missing_inputs])),
        warnings=["Final development capacity may be affected by site plan review, design requirements, fire and building codes, accessibility, circulation, utilities, environmental conditions, agency approvals, and other property-specific constraints."],
    )
