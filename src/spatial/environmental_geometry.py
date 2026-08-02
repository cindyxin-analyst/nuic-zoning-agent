from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from shapely.geometry import mapping, shape
from shapely.validation import make_valid

from src.spatial.crs import PROJECTED_CRS, SpatialCRSError, project_geometry


class EnvironmentalGeometryError(RuntimeError): pass


@dataclass(frozen=True)
class NormalizedGeometry:
    geometry: dict[str, Any]
    source_crs: str
    calculation_crs: str
    warnings: tuple[str, ...] = field(default_factory=tuple)


def normalize_geometry(geometry: dict[str, Any], *, source_crs: str = "EPSG:4326",
                       repair: bool = True) -> NormalizedGeometry:
    try:
        item = shape(geometry)
    except Exception as exc:
        raise EnvironmentalGeometryError("INVALID_GEOMETRY") from exc
    if item.is_empty:
        raise EnvironmentalGeometryError("INVALID_GEOMETRY: empty geometry")
    warnings: list[str] = []
    if not item.is_valid:
        if not repair: raise EnvironmentalGeometryError("INVALID_GEOMETRY")
        repaired = make_valid(item)
        if repaired.is_empty or not repaired.is_valid:
            raise EnvironmentalGeometryError("INVALID_GEOMETRY")
        item = repaired
        warnings.append("Invalid geometry repaired with Shapely make_valid.")
    try:
        projected = project_geometry(mapping(item), source_crs=source_crs, target_crs=PROJECTED_CRS)
    except SpatialCRSError as exc:
        raise EnvironmentalGeometryError("PROJECTION_FAILED") from exc
    return NormalizedGeometry(projected, source_crs, PROJECTED_CRS, tuple(warnings))


def project_environmental_geometry(geometry: dict[str, Any], *, source_crs: str,
                                   target_crs: str = PROJECTED_CRS) -> dict[str, Any]:
    try:
        return project_geometry(geometry, source_crs=source_crs, target_crs=target_crs)
    except SpatialCRSError as exc:
        raise EnvironmentalGeometryError("PROJECTION_FAILED") from exc


def calculate_intersection_area(parcel: dict[str, Any], feature: dict[str, Any]) -> float:
    try:
        return max(0.0, float(shape(parcel).intersection(shape(feature)).area))
    except Exception as exc:
        raise EnvironmentalGeometryError("INVALID_GEOMETRY") from exc


def calculate_affected_parcel_percent(intersection_area_sqft: float,
                                      parcel_area_sqft: float) -> float:
    if parcel_area_sqft <= 0: raise EnvironmentalGeometryError("INVALID_GEOMETRY: parcel area")
    return min(100.0, max(0.0, intersection_area_sqft / parcel_area_sqft * 100.0))


def calculate_distance_ft(parcel: dict[str, Any], feature: dict[str, Any]) -> float:
    try:
        return max(0.0, float(shape(parcel).distance(shape(feature))))
    except Exception as exc:
        raise EnvironmentalGeometryError("INVALID_GEOMETRY") from exc
