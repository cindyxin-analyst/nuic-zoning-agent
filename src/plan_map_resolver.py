from __future__ import annotations

import re
from typing import Iterable

from shapely.geometry import LineString, Polygon, shape

from src.schemas.plan_maps import (
    BonusEligibilityResult,
    FrontageSidewalkRequirement,
    MapEligibilityResult,
    ParcelFrontage,
    PlanMapRuleFeature,
    PlanMapRuleLayer,
    SidewalkRequirementResult,
)


def _geometry(value: dict):
    if "rings" in value:
        return Polygon(value["rings"][0], value["rings"][1:])
    if "paths" in value:
        return LineString(value["paths"][0])
    return shape(value)


def _street_key(value: str | None) -> str:
    text = re.sub(r"[^a-z0-9 ]", " ", (value or "").casefold())
    replacements = {
        "avenue": "ave", "boulevard": "blvd", "street": "st",
        "road": "rd", "place": "pl", "highway": "hwy",
    }
    return " ".join(replacements.get(part, part) for part in text.split())


class PlanMapResolver:
    def __init__(self, layers: Iterable[PlanMapRuleLayer]) -> None:
        self._layers = {
            (item.plan_id, item.map_number): item for item in layers
        }

    def layer(self, plan_id: str, map_number: str) -> PlanMapRuleLayer | None:
        return self._layers.get((plan_id, str(map_number)))

    def intersecting(
        self, parcel_geometry: dict, layer: PlanMapRuleLayer
    ) -> list[tuple[PlanMapRuleFeature, float]]:
        parcel = _geometry(parcel_geometry)
        matches = []
        for feature in layer.features:
            candidate = _geometry(feature.geometry)
            if parcel.intersects(candidate):
                matches.append((feature, parcel.intersection(candidate).area))
        return matches


def resolve_map5_sidewalk_requirement(
    parcel_geometry: dict,
    parcel_frontages: list[ParcelFrontage],
    map5_layer: PlanMapRuleLayer,
) -> SidewalkRequirementResult:
    if map5_layer.qa_status != "verified":
        return SidewalkRequirementResult(
            status="unresolved",
            frontages=[
                FrontageSidewalkRequirement(
                    frontage_street=item.street_name,
                    spatial_status="query_failed",
                    warnings=["Map 5 geospatial features have not passed QA."],
                )
                for item in parcel_frontages
            ],
        )
    resolver = PlanMapResolver([map5_layer])
    matches = resolver.intersecting(parcel_geometry, map5_layer)
    output: list[FrontageSidewalkRequirement] = []
    for frontage in parcel_frontages:
        candidates = [
            feature
            for feature, _area in matches
            if not feature.street_name
            or _street_key(feature.street_name) == _street_key(frontage.street_name)
        ]
        feature = candidates[0] if candidates else None
        width = (
            float(feature.value)
            if feature and isinstance(feature.value, (int, float))
            else None
        )
        setback = None
        warnings: list[str] = []
        if width is not None and frontage.source_verified and frontage.existing_curb_to_property_line_ft is not None:
            setback = max(0.0, width - frontage.existing_curb_to_property_line_ft)
        elif width is not None:
            warnings.append(
                "Numeric front setback pending verified curb/ROW geometry."
            )
        output.append(
            FrontageSidewalkRequirement(
                frontage_street=frontage.street_name,
                required_facade_to_curb_width_ft=width,
                required_front_setback_ft=setback,
                map_feature_id=feature.feature_id if feature else None,
                spatial_status="resolved" if feature else "not_mapped",
                citation=feature.citation if feature else None,
                warnings=warnings,
            )
        )
    if output and all(item.required_front_setback_ft is not None for item in output):
        status = "verified"
    elif any(item.required_facade_to_curb_width_ft is not None for item in output):
        status = "conditional"
    else:
        status = "not_mapped"
    return SidewalkRequirementResult(status=status, frontages=output)


def resolve_plan_map_eligibility(
    parcel_geometry: dict,
    plan_id: str,
    *,
    resolver: PlanMapResolver,
    map_number: str = "3",
    eligibility_type: str = "corner_bonus",
) -> MapEligibilityResult:
    layer = resolver.layer(plan_id, map_number)
    if layer is None or layer.qa_status != "verified" or not layer.applicability_criterion:
        return MapEligibilityResult(
            spatial_status="unresolved",
            applicable_rule=eligibility_type,
            warnings=["The plan map or its controlling applicability criterion is unresolved."],
        )
    matches = resolver.intersecting(parcel_geometry, layer)
    if not matches:
        status = "not_eligible"
    else:
        parcel_area = _geometry(parcel_geometry).area
        intersection = sum(area for _feature, area in matches)
        status = "eligible" if intersection >= parcel_area * 0.999 else "partially_intersecting"
    return MapEligibilityResult(
        spatial_status=status,
        matched_feature_ids=[item.feature_id for item, _ in matches],
        intersection_area_sqft=sum(area for _, area in matches) or None,
        applicable_rule=layer.applicability_criterion,
        citations=[item.citation for item, _ in matches],
    )


def assess_bonus_eligibility(
    *, map_result: MapEligibilityResult, lot_area_eligible: bool | None,
    sidewalk_eligible: bool | None, use_eligible: bool | None,
    design_eligible: bool | None, base_max_stories: int | None,
    base_max_height_ft: float | None, candidate_bonus_stories: int | None,
    candidate_bonus_height_ft: float | None,
) -> BonusEligibilityResult:
    map_check = (
        True if map_result.spatial_status == "eligible"
        else False if map_result.spatial_status == "not_eligible"
        else None
    )
    checks = [
        map_check, lot_area_eligible, sidewalk_eligible, use_eligible, design_eligible,
    ]
    if False in checks:
        final = "not_eligible"
    elif all(value is True for value in checks):
        final = "eligible"
    elif map_result.spatial_status in {"eligible", "partially_intersecting"}:
        final = "potentially_eligible"
    else:
        final = "unresolved"
    return BonusEligibilityResult(
        map_eligible=(
            True if map_result.spatial_status == "eligible"
            else False if map_result.spatial_status == "not_eligible" else None
        ),
        lot_area_eligible=lot_area_eligible,
        sidewalk_eligible=sidewalk_eligible,
        use_eligible=use_eligible,
        design_eligible=design_eligible,
        final_status=final,
        base_max_stories=base_max_stories,
        base_max_height_ft=base_max_height_ft,
        bonus_max_stories=(
            candidate_bonus_stories if final == "eligible" else None
        ),
        bonus_max_height_ft=(
            candidate_bonus_height_ft if final == "eligible" else None
        ),
        conditions=[
            "Potential bonus values never replace the canonical base maximum until every required condition is verified."
        ],
        citations=map_result.citations,
    )
