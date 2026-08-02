from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from shapely.geometry import mapping, shape
from shapely.ops import transform

PROJECTED_CRS = "EPSG:3424"  # NAD83 / New Jersey (ftUS)
WGS84_CRS = "EPSG:4326"
DISTANCE_UNIT = "ft"
AREA_UNIT = "sqft"


class SpatialCRSError(RuntimeError):
    pass


def validate_same_crs(*crs_values: str) -> None:
    normalized = {value.strip().upper() for value in crs_values if value}
    if len(normalized) > 1:
        raise SpatialCRSError(f"CRS mismatch: {sorted(normalized)}")


def project_geometry(geometry: dict[str, Any], *, source_crs: str, target_crs: str) -> dict[str, Any]:
    if source_crs.upper() == target_crs.upper():
        return geometry
    try:
        from pyproj import Transformer
    except ImportError as exc:
        raise SpatialCRSError("pyproj is required for regulatory distance calculations") from exc
    transformer = Transformer.from_crs(source_crs, target_crs, always_xy=True)
    projected = transform(transformer.transform, shape(geometry))
    if projected.is_empty or not projected.is_valid:
        raise SpatialCRSError("Projected geometry is empty or invalid")
    return mapping(projected)


def to_projected_feet(geometry: dict[str, Any], *, source_crs: str = WGS84_CRS) -> dict[str, Any]:
    return project_geometry(geometry, source_crs=source_crs, target_crs=PROJECTED_CRS)


def to_wgs84(geometry: dict[str, Any], *, source_crs: str = PROJECTED_CRS) -> dict[str, Any]:
    return project_geometry(geometry, source_crs=source_crs, target_crs=WGS84_CRS)


@dataclass(frozen=True)
class GeometryCalculationMetadata:
    source_crs: str
    calculation_crs: str = PROJECTED_CRS
    output_unit: str = DISTANCE_UNIT
