from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any
import hashlib
import json

from src.calculations.development_option_builder import (
    DEVELOPMENT_OPTION_POLICIES,
    build_option_assumptions,
    planning_input,
    story_bounds,
)
from src.schemas.development_options import (
    DevelopmentOption,
    DevelopmentOptionComparison,
    DevelopmentOptionStatus,
    DevelopmentOptionsResult,
    DevelopmentOptionType,
    UpsideLegalPathwayStatus,
)
from src.schemas.development_scenario import (
    DevelopmentScenarioInputs,
    DevelopmentScenarioResult,
    ScenarioCalculationStatus,
    ScenarioEvidenceReference,
    ScenarioInputStatus,
)
from src.services.development_scenario_service import calculate_option_scenario


D = Decimal
LEGAL_TERMS = (
    "variance", "bonus", "density bonus",
    "affordable housing", "special exception", "lot consolidation",
    "site assemblage", "transfer of development rights", "plan amendment",
    "special approval",
)


def resolve_upside_legal_pathway(
    findings: Sequence[dict[str, Any]],
) -> tuple[UpsideLegalPathwayStatus, str | None, list[ScenarioEvidenceReference]]:
    matches = []
    for item in findings:
        text = " ".join(
            str(item.get(key) or "")
            for key in ("category", "finding", "notes", "conditions")
        ).casefold()
        if any(
            marker in text
            for marker in (
                "not identified", "no source-supported", "no separate",
                "could not be identified",
            )
        ):
            continue
        if any(term in text for term in LEGAL_TERMS):
            matches.append(item)
    if not matches:
        return UpsideLegalPathwayStatus.NOT_IDENTIFIED, None, []
    if any(str(item.get("status")).casefold() == "conflict" for item in matches):
        return UpsideLegalPathwayStatus.CONFLICT, None, []
    verified = [
        item for item in matches
        if item.get("rule_verified")
        and item.get("source_refs")
        and str(item.get("legal_pathway_status") or "").casefold() == "verified"
        and item.get("eligibility_verified") is True
        and item.get("magnitude") is not None
    ]
    selected = verified[0] if verified else matches[0]
    refs = [
        ScenarioEvidenceReference.model_validate(item)
        for item in selected.get("source_refs", [])
    ]
    status = (
        UpsideLegalPathwayStatus.VERIFIED
        if verified
        else UpsideLegalPathwayStatus.POTENTIAL
    )
    return status, str(selected.get("finding") or selected.get("category")), refs


def _is_value(result: DevelopmentScenarioResult | None, key: str) -> bool:
    return bool(
        result
        and key in result.calculations
        and result.calculations[key].value is not None
        and result.calculations[key].status
        not in {
            ScenarioCalculationStatus.BLOCKED,
            ScenarioCalculationStatus.REQUIRES_REVIEW,
        }
    )


def _range(
    lower: DevelopmentScenarioResult | None,
    upper: DevelopmentScenarioResult | None,
    key: str,
    *,
    integer: bool = False,
):
    if not _is_value(lower, key) or not _is_value(upper, key):
        return None
    values = [
        lower.calculations[key].raw_value
        if lower.calculations[key].raw_value is not None
        else D(str(lower.calculations[key].value)),
        upper.calculations[key].raw_value
        if upper.calculations[key].raw_value is not None
        else D(str(upper.calculations[key].value)),
    ]
    ordered = sorted(values)
    return (
        (int(ordered[0]), int(ordered[1]))
        if integer else (ordered[0], ordered[1])
    )


def _unresolved(inputs: DevelopmentScenarioInputs) -> list[str]:
    unresolved: list[str] = []
    for label, item in (
        ("actual lot width", inputs.parcel.lot_width_ft),
        ("actual lot depth", inputs.parcel.lot_depth_ft),
        ("maximum lot coverage", inputs.rules.max_lot_coverage_pct),
        ("maximum stories", inputs.rules.max_stories),
        ("maximum height", inputs.rules.max_height_ft),
        ("FAR", inputs.rules.far),
        ("building form", inputs.rules.building_type),
        ("front setback", inputs.rules.setbacks.front_ft),
        ("rear setback", inputs.rules.setbacks.rear_ft),
        ("left side setback", inputs.rules.setbacks.side_left_ft),
        ("right side setback", inputs.rules.setbacks.side_right_ft),
    ):
        if item.status not in {
            ScenarioInputStatus.VERIFIED,
            ScenarioInputStatus.NOT_APPLICABLE,
            ScenarioInputStatus.NOT_SEPARATELY_REGULATED,
        }:
            unresolved.append(label)
    for label, item in (
        ("density", inputs.rules.density_limit),
        ("parking", inputs.rules.parking_ratio),
        ("open space", inputs.rules.open_space_requirement),
    ):
        if item.status not in {
            ScenarioInputStatus.VERIFIED,
            ScenarioInputStatus.NOT_APPLICABLE,
            ScenarioInputStatus.NOT_SEPARATELY_REGULATED,
        }:
            unresolved.append(label)
    return unresolved


def determine_development_option_status(
    *,
    option_type: DevelopmentOptionType,
    lower_result: DevelopmentScenarioResult | None,
    upper_result: DevelopmentScenarioResult | None,
    verified_rules: Any,
    unresolved_items: Sequence[str],
    exceeds_verified_limits: Sequence[str],
    legal_pathway_status: UpsideLegalPathwayStatus,
) -> DevelopmentOptionStatus:
    if option_type is DevelopmentOptionType.UPSIDE:
        if legal_pathway_status in {
            UpsideLegalPathwayStatus.NOT_IDENTIFIED,
            UpsideLegalPathwayStatus.CONFLICT,
        }:
            return DevelopmentOptionStatus.UNSUPPORTED_NOT_RECOMMENDED
        if exceeds_verified_limits:
            return DevelopmentOptionStatus.VARIANCE_LIKELY
        return DevelopmentOptionStatus.REQUIRES_VERIFICATION
    results = [item for item in (lower_result, upper_result) if item]
    if any(
        result.calculations["buildable_footprint"].status
        is ScenarioCalculationStatus.ASSUMPTION_BASED_ESTIMATE
        for result in results
    ):
        return DevelopmentOptionStatus.REQUIRES_VERIFICATION
    if exceeds_verified_limits:
        return DevelopmentOptionStatus.VARIANCE_LIKELY
    if unresolved_items:
        return DevelopmentOptionStatus.REQUIRES_VERIFICATION
    conditional_form = (
        verified_rules.building_type.status is ScenarioInputStatus.VERIFIED
        and bool(verified_rules.building_type.value)
    )
    return (
        DevelopmentOptionStatus.POTENTIALLY_PERMITTED
        if conditional_form
        else DevelopmentOptionStatus.BY_RIGHT
    )


def _source_refs(*results: DevelopmentScenarioResult | None):
    refs = {}
    for result in results:
        if not result:
            continue
        for calculation in result.calculations.values():
            for ref in calculation.source_refs:
                if ref.document_id.startswith("parcel:"):
                    continue
                refs[(ref.document_id, ref.section_id, ref.page_number)] = ref
    return list(refs.values())


def _verified_inputs(inputs: DevelopmentScenarioInputs) -> list[str]:
    values = []
    if inputs.parcel.lot_area_sqft.status is ScenarioInputStatus.VERIFIED:
        values.append("Verified lot area")
    for label, item in (
        ("Verified maximum stories", inputs.rules.max_stories),
        ("Verified maximum height", inputs.rules.max_height_ft),
        ("Verified lot coverage", inputs.rules.max_lot_coverage_pct),
        ("Verified FAR", inputs.rules.far),
    ):
        if item.status in {
            ScenarioInputStatus.VERIFIED,
            ScenarioInputStatus.NOT_APPLICABLE,
            ScenarioInputStatus.NOT_SEPARATELY_REGULATED,
        }:
            values.append(label)
    return values


def build_development_options(
    *,
    scenario_inputs: DevelopmentScenarioInputs,
    normalized_address: str | None = None,
    property_identifier: str | None = None,
    legal_pathway_findings: Sequence[dict[str, Any]] = (),
    analysis_id: str | None = None,
    context_version: str | None = None,
) -> DevelopmentOptionsResult:
    """Run six local Phase 19 calculations over one canonical input catalog."""
    rules = scenario_inputs.rules
    max_stories = (
        int(rules.max_stories.value)
        if rules.max_stories.status is ScenarioInputStatus.VERIFIED
        and rules.max_stories.value is not None
        else 1
    )
    max_height = (
        rules.max_height_ft.value
        if rules.max_height_ft.status is ScenarioInputStatus.VERIFIED
        else None
    )
    pathway_status, pathway, pathway_refs = resolve_upside_legal_pathway(
        legal_pathway_findings
    )

    # Probe only the already supplied canonical rules and facts; no external I/O.
    probe_assumptions = scenario_inputs.assumptions.model_copy(
        update={
            "scenario_stories": planning_input(D(max_stories), "stories", "Probe"),
            "planning_efficiency_pct": planning_input(D("80"), "%", "Probe"),
            "average_unit_size_sqft": planning_input(D("750"), "sqft/unit", "Probe"),
            "ground_floor_nonresidential_sqft": planning_input(D("0"), "sqft", "Probe"),
            "parking_area_sqft": planning_input(D("0"), "sqft", "Probe"),
            "other_nonresidential_sqft": planning_input(D("0"), "sqft", "Probe"),
            "average_floor_to_floor_height_ft": planning_input(D("10"), "ft/story", "Probe"),
            "apply_rectangular_setback_estimate": True,
            "assumed_average_floor_plate_sqft": None,
            "assumed_floor_plate_pct_of_lot": None,
        }
    )
    probe = calculate_option_scenario(
        verified_parcel_facts=scenario_inputs.parcel,
        verified_regulatory_rules=rules,
        assumptions=probe_assumptions,
    )
    probe_footprint = probe.calculations["buildable_footprint"]
    verified_footprint = (
        probe_footprint.raw_value
        if probe_footprint.status in {
            ScenarioCalculationStatus.CALCULATED,
            ScenarioCalculationStatus.VERIFIED_CALCULATION,
        }
        else None
    )
    shared_unresolved = _unresolved(scenario_inputs)
    built: dict[DevelopmentOptionType, DevelopmentOption] = {}
    titles = {
        DevelopmentOptionType.CONSERVATIVE: "Scenario 1 — Conservative / Lower-risk",
        DevelopmentOptionType.MAXIMUM_BY_RIGHT: "Scenario 2 — Maximum By-right",
        DevelopmentOptionType.UPSIDE: "Scenario 3 — Upside / Requires Review",
    }
    risks = {
        DevelopmentOptionType.CONSERVATIVE: "lower",
        DevelopmentOptionType.MAXIMUM_BY_RIGHT: "moderate",
        DevelopmentOptionType.UPSIDE: "very_high",
    }
    for option_type in DevelopmentOptionType:
        allow_extra = (
            option_type is DevelopmentOptionType.UPSIDE
            and pathway_status is UpsideLegalPathwayStatus.POTENTIAL
        )
        stories = story_bounds(
            option_type=option_type,
            verified_max_stories=max_stories,
            verified_max_height_ft=max_height,
            floor_to_floor_height_ft=DEVELOPMENT_OPTION_POLICIES[
                option_type
            ].floor_to_floor_height_ft or D("10"),
            allow_extra_story=allow_extra,
        )
        lower_result = upper_result = None
        lower_assumptions = build_option_assumptions(
            base_inputs=scenario_inputs,
            option_type=option_type,
            boundary="lower",
            verified_footprint_sqft=verified_footprint,
            story_range=stories,
        )
        upper_assumptions = build_option_assumptions(
            base_inputs=scenario_inputs,
            option_type=option_type,
            boundary="upper",
            verified_footprint_sqft=verified_footprint,
            story_range=stories,
        )
        if not (
            option_type is DevelopmentOptionType.UPSIDE
            and pathway_status
            in {
                UpsideLegalPathwayStatus.NOT_IDENTIFIED,
                UpsideLegalPathwayStatus.CONFLICT,
            }
        ):
            lower_result = calculate_option_scenario(
                verified_parcel_facts=scenario_inputs.parcel,
                verified_regulatory_rules=rules,
                assumptions=lower_assumptions,
            ).model_copy(update={
                "disclaimer": (
                    "This is a planning estimate, not a municipal unit determination."
                )
            })
            upper_result = calculate_option_scenario(
                verified_parcel_facts=scenario_inputs.parcel,
                verified_regulatory_rules=rules,
                assumptions=upper_assumptions,
            ).model_copy(update={
                "disclaimer": (
                    "This is a planning estimate, not a municipal unit determination."
                )
            })
        exceeds = []
        for result in (lower_result, upper_result):
            if not result or not result.lot_eligibility:
                continue
            for key in ("stories", "height"):
                check = result.lot_eligibility.checks.get(key)
                if check and check.status == "fail":
                    exceeds.append(check.reason or f"{key} exceeds verified limit")
        option_unresolved = list(shared_unresolved)
        if verified_footprint is None:
            option_unresolved.append("verified building footprint")
        status = determine_development_option_status(
            option_type=option_type,
            lower_result=lower_result,
            upper_result=upper_result,
            verified_rules=rules,
            unresolved_items=option_unresolved,
            exceeds_verified_limits=list(dict.fromkeys(exceeds)),
            legal_pathway_status=pathway_status,
        )
        assumptions_used = [
            f"Stories: {stories[0]}–{stories[1]} — planning assumption",
            (
                f"Planning efficiency: "
                f"{DEVELOPMENT_OPTION_POLICIES[option_type].planning_efficiency_low_pct}%–"
                f"{DEVELOPMENT_OPTION_POLICIES[option_type].planning_efficiency_high_pct}%"
            ),
            (
                f"Average unit size: "
                f"{DEVELOPMENT_OPTION_POLICIES[option_type].average_unit_size_low_sqft}–"
                f"{DEVELOPMENT_OPTION_POLICIES[option_type].average_unit_size_high_sqft} sq ft"
            ),
        ]
        if verified_footprint is None:
            low_pct = lower_assumptions.assumed_floor_plate_pct_of_lot.value
            high_pct = upper_assumptions.assumed_floor_plate_pct_of_lot.value
            assumptions_used.append(
                f"Planning floor plate: {low_pct}%–{high_pct}% of lot area — planning assumption"
            )
        built[option_type] = DevelopmentOption(
            option_id=option_type.value,
            option_type=option_type,
            title=titles[option_type],
            status=status,
            assumptions=upper_assumptions,
            lower_result=lower_result,
            upper_result=upper_result,
            representative_result=upper_result or lower_result,
            story_range=stories,
            footprint_range_sqft=_range(lower_result, upper_result, "buildable_footprint"),
            gross_floor_area_range_sqft=_range(lower_result, upper_result, "gross_floor_area"),
            net_residential_area_range_sqft=_range(lower_result, upper_result, "net_residential_area"),
            unit_range=_range(lower_result, upper_result, "estimated_units", integer=True),
            parking_range=_range(lower_result, upper_result, "required_parking", integer=True),
            average_unit_size_range_sqft=tuple(sorted((
                DEVELOPMENT_OPTION_POLICIES[option_type].average_unit_size_low_sqft,
                DEVELOPMENT_OPTION_POLICIES[option_type].average_unit_size_high_sqft,
            ))),
            approval_risk=risks[option_type],
            verified_inputs=_verified_inputs(scenario_inputs),
            assumptions_used=assumptions_used,
            controlling_constraints=list(dict.fromkeys(
                value for result in (lower_result, upper_result) if result
                for value in result.constraints.values()
                if value and value != "Requires review"
            )),
            unresolved_items=list(dict.fromkeys(option_unresolved)),
            exceeds_verified_limits=list(dict.fromkeys(exceeds)),
            required_reviews=[
                "Architect and planner massing review",
                "Jersey City zoning confirmation",
                *(
                    ["Independent legal-pathway verification"]
                    if option_type is DevelopmentOptionType.UPSIDE else []
                ),
            ],
            rationale=[
                "Uses the shared verified parcel facts and regulatory catalog.",
                "All numerical outputs are produced by the deterministic scenario calculator.",
            ],
            recommendation_notes=[],
            legal_pathway=pathway if option_type is DevelopmentOptionType.UPSIDE else None,
            legal_pathway_status=(
                pathway_status if option_type is DevelopmentOptionType.UPSIDE
                else UpsideLegalPathwayStatus.NOT_IDENTIFIED
            ),
            legal_pathway_source_refs=(
                pathway_refs if option_type is DevelopmentOptionType.UPSIDE else []
            ),
            source_refs=[
                *_source_refs(lower_result, upper_result),
                *(pathway_refs if option_type is DevelopmentOptionType.UPSIDE else []),
            ],
            recommended=False,
        )

    maximum = built[DevelopmentOptionType.MAXIMUM_BY_RIGHT]
    conservative = built[DevelopmentOptionType.CONSERVATIVE]
    recommended_type = (
        DevelopmentOptionType.MAXIMUM_BY_RIGHT
        if maximum.status in {
            DevelopmentOptionStatus.BY_RIGHT,
            DevelopmentOptionStatus.POTENTIALLY_PERMITTED,
        }
        else DevelopmentOptionType.CONSERVATIVE
    )
    built[recommended_type] = built[recommended_type].model_copy(
        update={"recommended": True}
    )
    all_refs = {
        (ref.document_id, ref.section_id, ref.page_number): ref
        for option in built.values() for ref in option.source_refs
    }
    return DevelopmentOptionsResult(
        property_identifier=property_identifier,
        normalized_address=normalized_address,
        analysis_id=analysis_id,
        context_version=context_version,
        scenario_input_hash=_scenario_input_hash(
            normalized_address, scenario_inputs, context_version
        ),
        conservative=built[DevelopmentOptionType.CONSERVATIVE],
        maximum_by_right=built[DevelopmentOptionType.MAXIMUM_BY_RIGHT],
        upside=built[DevelopmentOptionType.UPSIDE],
        selected_option_id=recommended_type.value,
        comparison=DevelopmentOptionComparison(
            lowest_approval_risk_option_id=DevelopmentOptionType.CONSERVATIVE.value,
            highest_intensity_option_id=DevelopmentOptionType.UPSIDE.value,
            recommended_option_id=recommended_type.value,
            comparison_notes=[
                "Recommendation balances calculable intensity with approval and verification risk.",
                "The upside option is not recommended without a verified legal pathway.",
            ],
        ),
        shared_verified_inputs=_verified_inputs(scenario_inputs),
        shared_unresolved_items=shared_unresolved,
        source_refs=list(all_refs.values()),
    )


def build_development_options_from_analysis(
    analysis: dict[str, Any],
) -> DevelopmentOptionsResult:
    """Thin canonical-analysis adapter; performs no retrieval or external I/O."""
    inputs = DevelopmentScenarioInputs.model_validate(analysis["scenario_inputs"])
    sources = {
        item.get("source_id"): item
        for item in analysis.get("sources", [])
        if item.get("source_id")
    }
    findings = []
    for finding in [
        *analysis.get("potential_development", []),
        *analysis.get("development_standards", []),
    ]:
        enriched = dict(finding)
        enriched["source_refs"] = [
            {
                "document_id": source["document_id"],
                "section_id": source.get("section"),
                "page_number": source.get("page"),
                "source_index": source_id,
            }
            for source_id in finding.get("source_ids", [])
            if (source := sources.get(source_id)) and source.get("document_id")
        ]
        findings.append(enriched)
    summary = analysis.get("property_summary") or {}
    return build_development_options(
        scenario_inputs=inputs,
        normalized_address=summary.get("normalized_address"),
        analysis_id=analysis.get("analysis_id") or analysis.get("property_fingerprint"),
        context_version=analysis.get("context_version") or analysis.get("property_fingerprint"),
        property_identifier="|".join(
            str(summary.get(key) or "") for key in ("block", "lot")
        ) or None,
        legal_pathway_findings=findings,
    )


def _scenario_input_hash(address, inputs, context_version) -> str:
    try:
        from src.runtime_context import get_runtime_context
        runtime_version = get_runtime_context().runtime_version or "unknown"
    except Exception:
        runtime_version = "unknown"
    payload = {
        "normalized_address": address,
        "scenario_inputs": inputs.model_dump(mode="json"),
        "context_version": context_version,
        "active_runtime_version": runtime_version,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
