from __future__ import annotations

from src.schemas.plan_maps import FrontageSidewalkRequirement
from src.spatial.models import CalculationInput, CurbDistanceResult, FrontSetbackResult


def calculate_front_setback_by_frontage(
    sidewalk_requirement: FrontageSidewalkRequirement,
    curb_distance: CurbDistanceResult,
) -> FrontSetbackResult:
    required = sidewalk_requirement.required_facade_to_curb_width_ft
    existing = curb_distance.controlling_distance_ft
    qa = getattr(sidewalk_requirement, "qa_status", "review_required")
    if required is None:
        status = "unresolved"
    elif existing is None or curb_distance.status == "unresolved":
        status = "conditional"
    elif qa == "verified":
        status = "verified"
    else:
        status = "conditional"
    setback = max(0.0, required - existing) if status == "verified" else None
    return FrontSetbackResult(
        frontage_id=getattr(sidewalk_requirement, "frontage_id", "") or curb_distance.frontage_id,
        street_name=getattr(sidewalk_requirement, "street_name", None) or sidewalk_requirement.frontage_street,
        status=status,
        required_facade_to_curb_width_ft=required,
        controlling_curb_to_property_line_distance_ft=existing,
        required_property_line_setback_ft=setback,
        inputs=[
            CalculationInput(name="required_facade_to_curb_width", value=required, unit="ft"),
            CalculationInput(name="controlling_curb_to_property_line_distance", value=existing, unit="ft", source_ids=curb_distance.source_ids),
        ],
        method_metadata={"controlling_curb_statistic": "minimum_valid_distance", "sample_count": len(curb_distance.samples)},
        citations=[sidewalk_requirement.citation] if sidewalk_requirement.citation else [],
        warnings=[*sidewalk_requirement.warnings, *curb_distance.warnings],
    )
