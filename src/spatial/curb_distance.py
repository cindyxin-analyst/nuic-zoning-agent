from __future__ import annotations

from statistics import median

from shapely.geometry import Point, shape
from shapely.ops import nearest_points

from src.spatial.models import CurbDistanceResult, CurbDistanceSample, ParcelFrontage, SpatialFeatureMatch


def measure_curb_to_property_line(
    frontage: ParcelFrontage,
    curb_lines: list[SpatialFeatureMatch],
    row_geometry: list[SpatialFeatureMatch],
    *,
    sample_ratios: tuple[float, ...] = (0.1, 0.3, 0.5, 0.7, 0.9),
) -> CurbDistanceResult:
    verified = [item for item in curb_lines if item.qa_status == "verified"]
    if not verified:
        return CurbDistanceResult(frontage_id=frontage.frontage_id, status="unresolved", measurement_method="multiple local frontage samples", confidence="low", warnings=["Verified official curb geometry is unavailable."])
    line = shape(frontage.geometry)
    curb = shape(verified[0].geometry)
    samples: list[CurbDistanceSample] = []
    for index, ratio in enumerate(sample_ratios):
        property_point = line.interpolate(ratio, normalized=True)
        _, curb_point = nearest_points(property_point, curb)
        distance = property_point.distance(curb_point)
        samples.append(CurbDistanceSample(
            sample_id=f"{frontage.frontage_id}_{index}",
            frontage_position_ratio=ratio,
            property_point=(property_point.x, property_point.y),
            curb_point=(curb_point.x, curb_point.y),
            distance_ft=distance,
            valid=distance > 0,
            invalid_reason=None if distance > 0 else "zero_or_intersecting_distance",
        ))
    values = [item.distance_ft for item in samples if item.valid]
    return CurbDistanceResult(
        frontage_id=frontage.frontage_id,
        status="resolved" if len(values) == len(samples) else "partially_resolved" if values else "unresolved",
        samples=samples,
        minimum_valid_distance_ft=min(values) if values else None,
        maximum_valid_distance_ft=max(values) if values else None,
        median_distance_ft=median(values) if values else None,
        controlling_distance_ft=min(values) if values else None,
        measurement_method="minimum of multiple audited frontage samples",
        source_ids=sorted({item.source_id for item in verified}),
        confidence="high" if values else "low",
        warnings=["Nearest-point samples require street-side/topology QA before production verification."] if values else [],
    )
