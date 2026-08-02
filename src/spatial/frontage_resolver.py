from __future__ import annotations

from hashlib import sha256

from shapely.geometry import LineString, mapping, shape
from shapely.ops import linemerge, unary_union

from src.spatial.crs import PROJECTED_CRS, validate_same_crs
from src.spatial.models import ParcelFrontage, SpatialFeatureMatch
from src.spatial.street_names import normalize_street_name


def resolve_parcel_frontages(
    *,
    parcel_geometry: dict,
    parcel_crs: str,
    row_geometries: list[SpatialFeatureMatch],
    address_street: str | None = None,
    topology_tolerance_ft: float = 1.0,
    minimum_frontage_length_ft: float = 5.0,
) -> list[ParcelFrontage]:
    validate_same_crs(parcel_crs, PROJECTED_CRS, *(item.source_crs for item in row_geometries))
    parcel = shape(parcel_geometry)
    if parcel.is_empty or not parcel.is_valid:
        raise ValueError("A valid projected parcel polygon is required")
    matches: list[ParcelFrontage] = []
    address_key = normalize_street_name(address_street)
    for row in row_geometries:
        row_shape = shape(row.geometry)
        if row_shape.length < minimum_frontage_length_ft:
            continue
        adjacent = parcel.boundary.intersection(row_shape.buffer(topology_tolerance_ft))
        if adjacent.is_empty:
            continue
        unioned = unary_union(adjacent)
        merged = unioned if isinstance(unioned, LineString) else linemerge(unioned)
        parts = list(merged.geoms) if hasattr(merged, "geoms") else [merged]
        for index, part in enumerate(parts):
            if not isinstance(part, LineString) or part.length < minimum_frontage_length_ft:
                continue
            street_key = normalize_street_name(row.street_name)
            frontage_type = "primary" if address_key and street_key == address_key else "unclassified"
            digest = sha256(f"{row.feature_id}|{index}|{part.wkt}".encode()).hexdigest()[:12]
            matches.append(ParcelFrontage(
                frontage_id=f"frontage_{digest}",
                geometry=mapping(part),
                length_ft=part.length,
                street_name=row.street_name,
                normalized_street_name=street_key or None,
                street_feature_id=row.feature_id,
                frontage_type=frontage_type,
                adjacency_status="verified" if row.qa_status == "verified" else "probable",
                row_adjacency_length_ft=part.length,
                source_ids=[row.source_id],
                confidence="high" if row.qa_status == "verified" else "medium",
                warnings=[] if frontage_type == "primary" else ["Primary frontage not established from the address street."],
            ))
    if matches and not any(item.frontage_type == "primary" for item in matches):
        longest = max(matches, key=lambda item: item.length_ft)
        matches = [
            item.model_copy(update={"frontage_type": "primary" if item.frontage_id == longest.frontage_id else "secondary",
                                    "warnings": [*item.warnings, "Largest frontage used only as a fallback."]})
            for item in matches
        ]
    elif matches:
        matches = [item if item.frontage_type == "primary" else item.model_copy(update={"frontage_type": "secondary"}) for item in matches]
    return matches
