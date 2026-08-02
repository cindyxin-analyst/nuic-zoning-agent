from __future__ import annotations

from datetime import date
from typing import Any

from src.planning_precedents.repository import (
    DEFAULT_PRECEDENT_INDEX, load_precedent_cases,
)
from src.schemas.planning_precedent import PrecedentCase, PrecedentMatch
from src.spatial.environmental_geometry import (
    calculate_distance_ft, normalize_geometry,
)


DEFAULT_SIMILARITY_WEIGHTS = {
    "same_redevelopment_plan": 30, "same_base_zone": 15, "same_overlay": 5,
    "same_board_type": 8, "same_application_type": 7, "same_use": 15,
    "similar_lot_area": 10, "similar_lot_width": 5, "similar_lot_depth": 3,
    "similar_stories": 5, "similar_height": 5, "similar_units": 5,
    "same_relief_type": 10, "distance_under_half_mile": 5,
}


def _ratio_similar(first: float | None, second: float | None, tolerance: float) -> bool:
    if first in (None, 0) or second is None: return False
    return abs(first - second) / first <= tolerance


def _target_reliefs(scenario: dict[str, Any]) -> set[str]:
    values = scenario.get("relief_types") or scenario.get("requested_relief") or []
    return {str(item).casefold() for item in values}


def _distance(property_context: dict[str, Any], case: PrecedentCase) -> float | None:
    geometry = property_context.get("geometry")
    if geometry and case.geometry:
        try:
            first = normalize_geometry(geometry, source_crs=property_context.get("geometry_crs", "EPSG:4326"))
            second = normalize_geometry(case.geometry, source_crs=case.geometry_crs or "EPSG:4326")
            return calculate_distance_ft(first.geometry, second.geometry)
        except Exception:
            return None
    return None


def _band(score: float) -> str:
    if score >= 70: return "Highly Comparable"
    if score >= 45: return "Moderately Comparable"
    if score >= 20: return "Limited Comparability"
    return "Not Comparable"


def find_similar_precedent_cases(
    property_context: dict[str, Any], zoning_context: dict[str, Any],
    proposed_scenario: dict[str, Any] | None = None, limit: int = 10, *,
    cases: list[PrecedentCase] | None = None, index_path=DEFAULT_PRECEDENT_INDEX,
    weights: dict[str, float] | None = None,
) -> list[PrecedentMatch]:
    if limit <= 0 or limit > 50: raise ValueError("limit must be between 1 and 50")
    candidates = cases if cases is not None else load_precedent_cases(index_path)
    scenario = proposed_scenario or {}
    weights = {**DEFAULT_SIMILARITY_WEIGHTS, **(weights or {})}
    output = []
    target_reliefs = _target_reliefs(scenario)
    for case in candidates:
        if (
            case.municipality != "Jersey City" or case.superseded
            or not case.final_decision_status.startswith("Verified ")
            or case.extraction_status not in {"Validated", "Partially Validated"}
        ): continue
        if scenario.get("application_type") and case.application_type and (
            scenario["application_type"].casefold() != case.application_type.casefold()
        ): continue
        score = 0.0; reasons = []; differences = []
        def add(condition: bool, key: str, label: str):
            nonlocal score
            if condition:
                score += weights[key]; reasons.append(f"{label}: +{weights[key]:g}")
        target_rdp = zoning_context.get("redevelopment_plan")
        add(bool(target_rdp and case.redevelopment_plan and target_rdp.casefold() == case.redevelopment_plan.casefold()),
            "same_redevelopment_plan", "same RDP")
        target_zone = zoning_context.get("base_zone")
        add(bool(target_zone and case.zoning_district and target_zone.casefold() == case.zoning_district.casefold()),
            "same_base_zone", "same base zone")
        add(bool(set(zoning_context.get("overlay_zones", [])) & set(case.overlay_zones)), "same_overlay", "same overlay")
        add(bool(scenario.get("board_type") and case.board_type == scenario.get("board_type")), "same_board_type", "same board")
        add(bool(scenario.get("application_type") and case.application_type == scenario.get("application_type")),
            "same_application_type", "same application type")
        uses = {str(item).casefold() for item in scenario.get("proposed_use", [])}
        add(bool(uses & {item.casefold() for item in case.proposed_use}), "same_use", "same proposed use")
        for target_key, case_value, tolerance, weight_key, label in (
            ("lot_area_sqft", case.lot_area_sqft, .15, "similar_lot_area", "lot area within 15%"),
            ("lot_width_ft", case.lot_width_ft, .15, "similar_lot_width", "lot width within 15%"),
            ("lot_depth_ft", case.lot_depth_ft, .15, "similar_lot_depth", "lot depth within 15%"),
            ("proposed_stories", case.proposed_stories, .20, "similar_stories", "stories similar"),
            ("proposed_height_ft", case.proposed_height_ft, .20, "similar_height", "height similar"),
            ("proposed_units", case.proposed_units, .20, "similar_units", "unit count similar"),
        ):
            add(_ratio_similar(scenario.get(target_key) or property_context.get(target_key),
                               case_value, tolerance), weight_key, label)
        case_reliefs = {item.relief_type.casefold() for item in
                        [*case.requested_variances, *case.requested_deviations, *case.requested_waivers]}
        add(bool(target_reliefs & case_reliefs), "same_relief_type", "same relief type")
        distance = _distance(property_context, case)
        add(distance is not None and distance <= 2640, "distance_under_half_mile", "distance under 0.5 miles")
        if target_rdp and target_rdp != case.redevelopment_plan: differences.append("Different redevelopment plan.")
        if target_zone and target_zone != case.zoning_district: differences.append("Different base zoning.")
        if uses and not uses.intersection({item.casefold() for item in case.proposed_use}):
            differences.append("Materially different proposed use.")
        recency = (date.today() - case.decision_date).days if case.decision_date else None
        if recency is not None and recency > 3650:
            score = max(0, score - 10); differences.append("Decision is more than 10 years old: -10.")
        score = min(100, score / max(sum(weights.values()), 1) * 100)
        output.append(PrecedentMatch(
            case_id=case.case_id, case_number=case.case_number, similarity_score=score,
            similarity_band=_band(score), similarity_reasons=reasons,
            material_differences=differences, distance_ft=distance,
            decision_recency_days=recency, precedent_case=case,
        ))
    return sorted(output, key=lambda item: (-item.similarity_score, item.case_id))[:limit]
