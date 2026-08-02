from __future__ import annotations
from typing import Any

from src.approval_path.common import text_contains, truthy, value
from src.schemas.approval_path import BuildingCodeAssumptions, BuildingCodeScreeningResult


def _use_groups(principal: str | None, secondary: list[str]) -> list[str]:
    groups = []
    for use in [principal, *secondary]:
        low = (use or "").casefold()
        group = "R" if any(x in low for x in ("residential", "dwelling", "apartment")) else (
            "B" if any(x in low for x in ("office", "business")) else
            "M" if "retail" in low else "A" if any(x in low for x in ("restaurant", "assembly")) else None
        )
        if group and group not in groups: groups.append(group)
    return groups


def screen_building_code_feasibility(proposed_scenario: Any, building_assumptions: BuildingCodeAssumptions | dict | None, property_context=None, *, source_available=True) -> BuildingCodeScreeningResult:
    a = building_assumptions if isinstance(building_assumptions, BuildingCodeAssumptions) else BuildingCodeAssumptions.model_validate(building_assumptions or {})
    principal = a.principal_use or value(proposed_scenario, "principal_use", "proposed_use")
    secondary = a.secondary_uses or value(proposed_scenario, "secondary_uses", default=[]) or []
    groups = _use_groups(principal, secondary)
    mixed = a.mixed_use if a.mixed_use is not None else (len(groups) > 1)
    stories = value(proposed_scenario, "stories", "proposed_stories")
    units = value(proposed_scenario, "unit_count", "proposed_units")
    gfa = value(proposed_scenario, "gross_floor_area", "gross_floor_area_sqft")
    new = a.new_construction is True or text_contains(proposed_scenario, ("new construction",))
    change = a.change_of_use is True or text_contains(proposed_scenario, ("change of use",))
    rehab = a.rehabilitation is True
    missing = []
    if not principal: missing.append("floor-by-floor use")
    if a.construction_type is None: missing.append("construction type")
    if stories is None: missing.append("building stories")
    if gfa is None: missing.append("gross floor area")
    if a.sprinklered is None: missing.append("sprinkler status")
    status = "Partially Screened" if missing else "Preliminary Screening Complete"
    sprinkler_trigger = True if new and ((stories or 0) >= 3 or (units or 0) >= 3 or (gfa or 0) >= 10000) else None
    conclusion = (
        "Preliminary screening identifies code-review topics; an architect and code official "
        "must confirm the applicable construction codes and permit requirements."
    )
    result = BuildingCodeScreeningResult(
        screening_status=status, probable_use_groups=groups, probable_mixed_use=mixed,
        assumed_construction_type=a.construction_type,
        construction_type_status="Assumed" if a.construction_type else "Not Verified",
        height_area_review_required=True if new or stories or gfa else None,
        sprinkler_likely_required=sprinkler_trigger,
        fire_alarm_review_required=True if new or mixed else None,
        elevator_review_required=True if a.elevator_proposed or ((stories or 0) >= 4) else None,
        accessibility_review_required=True if new or change or a.addition else None,
        egress_complexity="Higher" if mixed or (stories or 0) >= 4 else ("Standard review required" if groups else None),
        fire_separation_review_required=True if mixed else None,
        occupancy_separation_review_required=True if mixed else None,
        change_of_use_trigger=True if change else None,
        rehabilitation_subcode_may_apply=True if rehab else None,
        energy_code_review_required=True if new or a.addition or rehab else None,
        plumbing_review_required=True if new or change or units else None,
        electrical_review_required=True if new or change or rehab else None,
        mechanical_review_required=True if new or change or rehab else None,
        required_professionals=["New Jersey licensed architect"],
        missing_inputs=missing,
        assumptions=[f"Use groups are preliminary: {', '.join(groups) or 'not calculable'}."],
        warnings=["Zoning status is distinct from building-code compliance.", "This screening does not establish code compliance or permit readiness."],
        overall_conclusion=conclusion,
    )
    if not source_available:
        result.screening_status = "Source Unavailable"
        result.warnings.append("SOURCE_UNAVAILABLE: building-code source could not be verified.")
    return result
