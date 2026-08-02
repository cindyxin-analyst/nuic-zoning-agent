from __future__ import annotations

from enum import Enum
from math import floor
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CalculationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    calculation_type: str
    formula: str
    inputs: dict[str, Any]
    input_sources: dict[str, Any]
    assumptions: list[str] = Field(default_factory=list)
    intermediate_steps: list[str] = Field(default_factory=list)
    output: Any
    unit: str | None = None
    reproducible: bool
    limitations: list[str] = Field(default_factory=list)
    calculation_id: str | None = None
    calculation_version: str = "buildable-calculation-v1"
    critical_input_statuses: dict[str, str] = Field(default_factory=dict)


def select_height_tier(
    tiers: list[dict[str, Any]], lot_area_sqft: float | None, *,
    input_sources: dict[str, Any],
) -> CalculationResult:
    selected = None
    if lot_area_sqft is not None:
        for tier in tiers:
            minimum = tier.get("min_lot_area_sqft")
            maximum = tier.get("max_lot_area_sqft")
            if (minimum is None or lot_area_sqft >= minimum) and (
                maximum is None or lot_area_sqft <= maximum
            ):
                selected = tier
                break
    return CalculationResult(
        calculation_type="select_height_tier",
        formula="first verified tier where min_lot_area <= lot_area <= max_lot_area",
        inputs={"tiers": tiers, "lot_area_sqft": lot_area_sqft},
        input_sources=input_sources,
        intermediate_steps=[f"matched={selected is not None}"],
        output=selected,
        reproducible=lot_area_sqft is not None and bool(tiers) and selected is not None,
        limitations=[] if selected else ["No verified matching height tier."],
    )


def calculate_setback_polygon(
    phase16_geospatial_output: dict[str, Any], *, input_sources: dict[str, Any],
) -> CalculationResult:
    """Adapter only: never constructs parcel/frontage geometry outside Phase 16."""
    verified = phase16_geospatial_output.get("status") == "verified"
    polygon = phase16_geospatial_output.get("setback_polygon") if verified else None
    return CalculationResult(
        calculation_type="setback_polygon",
        formula="Phase 16 verified geospatial output (no independent geometry inference)",
        inputs={"phase16_status": phase16_geospatial_output.get("status")},
        input_sources=input_sources,
        output=polygon,
        unit=None,
        reproducible=verified and polygon is not None,
        limitations=[] if verified and polygon is not None else [
            "Phase 16 setback geometry is not verified."
        ],
    )


def calculate_buildable_footprint(
    *, phase16_buildable_area_sqft: float | None, coverage_footprint_sqft: float | None,
    input_sources: dict[str, Any],
) -> CalculationResult:
    values = [
        value for value in (phase16_buildable_area_sqft, coverage_footprint_sqft)
        if value is not None
    ]
    output = min(values) if values else None
    return CalculationResult(
        calculation_type="buildable_footprint",
        formula="min(Phase 16 verified setback area, Phase 8 verified coverage footprint)",
        inputs={
            "phase16_buildable_area_sqft": phase16_buildable_area_sqft,
            "coverage_footprint_sqft": coverage_footprint_sqft,
        },
        input_sources=input_sources,
        intermediate_steps=[f"candidate footprints={values}"],
        output=output,
        unit="sqft",
        reproducible=bool(values),
        limitations=[] if len(values) == 2 else ["Only one verified footprint control was available."],
    )


def apply_story_stepbacks(
    *, base_footprint_sqft: float | None, stories: int | None,
    verified_story_plate_areas: list[float] | None, input_sources: dict[str, Any],
) -> CalculationResult:
    plates = verified_story_plate_areas
    reproducible = (
        base_footprint_sqft is not None and stories is not None
        and plates is not None and len(plates) == stories
    )
    return CalculationResult(
        calculation_type="story_stepbacks",
        formula="Use verified Phase 16 story-band plate areas",
        inputs={"base_footprint_sqft": base_footprint_sqft, "stories": stories,
                "verified_story_plate_areas": plates},
        input_sources=input_sources,
        output=plates if reproducible else None,
        unit="sqft_by_story",
        reproducible=reproducible,
        limitations=[] if reproducible else ["Verified story-band geometry is incomplete."],
    )


def calculate_floor_plate_by_story(
    verified_story_plate_areas: list[float] | None, *, input_sources: dict[str, Any],
) -> CalculationResult:
    return CalculationResult(
        calculation_type="floor_plate_by_story",
        formula="identity(Phase 16 verified story-band areas)",
        inputs={"verified_story_plate_areas": verified_story_plate_areas},
        input_sources=input_sources,
        output=verified_story_plate_areas,
        unit="sqft_by_story",
        reproducible=bool(verified_story_plate_areas),
        limitations=[] if verified_story_plate_areas else ["No verified story-band areas."],
    )


def calculate_gross_envelope(
    floor_plates_sqft: list[float] | None, *, input_sources: dict[str, Any],
) -> CalculationResult:
    output = sum(floor_plates_sqft) if floor_plates_sqft else None
    return CalculationResult(
        calculation_type="gross_envelope",
        formula="sum(verified floor plate area by story)",
        inputs={"floor_plates_sqft": floor_plates_sqft},
        input_sources=input_sources,
        intermediate_steps=[f"sum({floor_plates_sqft})={output}"] if output is not None else [],
        output=output,
        unit="sqft",
        reproducible=output is not None,
        limitations=[] if output is not None else ["Floor plates unresolved."],
    )


def calculate_parking_range(
    *, units: int | None, minimum_per_unit: float | None,
    maximum_per_unit: float | None, fixed_minimum: int = 0,
    input_sources: dict[str, Any],
) -> CalculationResult:
    low = None if units is None or minimum_per_unit is None else max(
        fixed_minimum, int(units * minimum_per_unit + 0.999999)
    )
    high = None if units is None or maximum_per_unit is None else floor(
        units * maximum_per_unit
    )
    return CalculationResult(
        calculation_type="parking_range",
        formula="ceil(units * verified minimum rate), floor(units * verified maximum rate)",
        inputs={"units": units, "minimum_per_unit": minimum_per_unit,
                "maximum_per_unit": maximum_per_unit, "fixed_minimum": fixed_minimum},
        input_sources=input_sources,
        output={"minimum": low, "maximum": high},
        unit="spaces",
        reproducible=units is not None and (low is not None or high is not None),
        limitations=[] if low is not None or high is not None else ["Parking rate unresolved."],
    )


def estimate_unit_capacity(
    *, gross_envelope_sqft: float | None, efficiency: float | None,
    average_unit_sqft: float | None, input_sources: dict[str, Any],
) -> CalculationResult:
    output = None
    if gross_envelope_sqft is not None and efficiency and average_unit_sqft:
        output = floor(gross_envelope_sqft * efficiency / average_unit_sqft)
    return CalculationResult(
        calculation_type="unit_capacity",
        formula="floor(gross_envelope_sqft * planning_efficiency / average_unit_sqft)",
        inputs={"gross_envelope_sqft": gross_envelope_sqft, "efficiency": efficiency,
                "average_unit_sqft": average_unit_sqft},
        input_sources=input_sources,
        assumptions=["Efficiency and average unit size are planning assumptions."],
        output=output,
        unit="units",
        reproducible=output is not None,
        limitations=["Not a legal density entitlement or architectural yield."],
    )


def compare_proposal_to_rules(
    proposal: dict[str, Any], verified_limits: dict[str, Any], *,
    input_sources: dict[str, Any],
) -> CalculationResult:
    comparisons: dict[str, str] = {}
    for proposal_field, rule_field in (
        ("desired_stories", "max_stories"),
        ("desired_height_ft", "max_height_ft"),
        ("parking_spaces", "parking_maximum"),
    ):
        proposed, limit = proposal.get(proposal_field), verified_limits.get(rule_field)
        comparisons[proposal_field] = (
            "unresolved" if proposed is None or limit is None
            else "complies" if proposed <= limit else "exceeds"
        )
    return CalculationResult(
        calculation_type="proposal_comparison",
        formula="proposal value <= corresponding verified limit",
        inputs={"proposal": proposal, "verified_limits": verified_limits},
        input_sources=input_sources,
        output=comparisons,
        reproducible=all(value != "unresolved" for value in comparisons.values()),
        limitations=["Use and approval-path checks are handled by the deliverability gate."],
    )


def classify_required_relief(
    comparison: CalculationResult, *, use_permitted: bool | None,
    plan_deviation_path_verified: bool, input_sources: dict[str, Any],
) -> CalculationResult:
    values = comparison.output if isinstance(comparison.output, dict) else {}
    if use_permitted is None or any(value == "unresolved" for value in values.values()):
        output = "not_enough_information"
    elif use_permitted and all(value == "complies" for value in values.values()):
        output = "potentially_by_right"
    elif plan_deviation_path_verified:
        output = "likely_deviation_required"
    else:
        output = "likely_variance_required"
    return CalculationResult(
        calculation_type="required_relief",
        formula="deterministic classification from verified use and proposal comparisons",
        inputs={"comparison": values, "use_permitted": use_permitted,
                "plan_deviation_path_verified": plan_deviation_path_verified},
        input_sources=input_sources,
        output=output,
        reproducible=output != "not_enough_information",
        limitations=["Final relief classification requires municipal review."],
    )


class DeliverabilityStatus(str, Enum):
    POTENTIALLY_BY_RIGHT = "potentially_by_right"
    CONDITIONALLY_FEASIBLE = "conditionally_feasible"
    LIKELY_DEVIATION_REQUIRED = "likely_deviation_required"
    LIKELY_VARIANCE_REQUIRED = "likely_variance_required"
    PLAN_AMENDMENT_REVIEW = "plan_amendment_review"
    NOT_ENOUGH_INFORMATION = "not_enough_information"
    CONFLICTING_SOURCES = "conflicting_sources"
    NOT_FEASIBLE_UNDER_ASSUMPTIONS = "not_feasible_under_assumptions"


class DeliverabilityGate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    controlling_zoning_verified: bool
    current_document_verified: bool
    parcel_geometry_verified: bool
    use_resolved: bool
    height_resolved: bool
    setbacks_resolved: bool
    parking_resolved: bool
    historic_overlay_resolved: bool
    flood_environment_checked: bool
    calculations_reproducible: bool
    blocking_conflicts: list[str] = Field(default_factory=list)
    status: DeliverabilityStatus


def evaluate_deliverability_gate(**facts: Any) -> DeliverabilityGate:
    conflicts = list(facts.get("blocking_conflicts") or [])
    required = (
        "controlling_zoning_verified", "current_document_verified",
        "parcel_geometry_verified", "use_resolved", "height_resolved",
        "setbacks_resolved", "parking_resolved", "historic_overlay_resolved",
        "flood_environment_checked", "calculations_reproducible",
    )
    if conflicts:
        status = DeliverabilityStatus.CONFLICTING_SOURCES
    elif not all(bool(facts.get(item)) for item in required):
        status = DeliverabilityStatus.NOT_ENOUGH_INFORMATION
    else:
        status = DeliverabilityStatus.POTENTIALLY_BY_RIGHT
    return DeliverabilityGate(**{item: bool(facts.get(item)) for item in required},
                              blocking_conflicts=conflicts, status=status)
