from __future__ import annotations

from typing import Any

from shapely.geometry import shape

from src.environmental.common import attributes, citation, feature_geometry
from src.integrations.gis.arcgis_client import ArcGISClient, GISSourceError
from src.schemas.environmental import ConstraintFinding, EnvironmentalConstraintResult
from src.spatial.environmental_geometry import (
    EnvironmentalGeometryError, calculate_affected_parcel_percent,
    calculate_intersection_area, normalize_geometry, project_environmental_geometry,
)


def get_fema_flood_constraints(
    parcel_geometry: dict[str, Any], *, source_crs: str = "EPSG:4326",
    client: ArcGISClient | None = None,
) -> EnvironmentalConstraintResult:
    try:
        parcel = normalize_geometry(parcel_geometry, source_crs=source_crs)
    except EnvironmentalGeometryError as exc:
        return EnvironmentalConstraintResult(
            geometry_crs=source_crs, overall_status="Not Verified",
            warnings=[str(exc)], data_quality_notes=["GIS-derived screening only. A boundary and topographic survey may be required."],
        )
    try:
        response = (client or ArcGISClient()).query_layer_by_geometry(
            "fema_nfhl", parcel_geometry, in_sr=int(source_crs.split(":")[-1]),
            out_sr=3424, requested_fields=("FLD_ZONE", "SFHA_TF", "FLOODWAY", "STATIC_BFE", "OBJECTID"),
        )
    except GISSourceError as exc:
        finding = ConstraintFinding(
            constraint_type="FEMA flood", status="Source Unavailable",
            finding="FEMA source unavailable.", development_implication="Flood screening could not be completed.",
            required_confirmation="Agency confirmation required.", data_quality_notes=[str(exc)],
        )
        return EnvironmentalConstraintResult(
            geometry_crs=parcel.calculation_crs, findings=[finding],
            overall_status="Source Unavailable", warnings=[str(exc)],
            data_quality_notes=[*parcel.warnings, "GIS-derived screening only. A boundary and topographic survey may be required."],
        )
    intersections: list[tuple[float, dict[str, Any], dict[str, Any]]] = []
    for feature in response["features"]:
        geometry = feature_geometry(feature)
        if geometry is None: continue
        try:
            projected = project_environmental_geometry(
                geometry, source_crs="EPSG:3424", target_crs="EPSG:3424"
            )
            area = calculate_intersection_area(parcel.geometry, projected)
        except EnvironmentalGeometryError:
            continue
        if area > 0: intersections.append((area, attributes(feature), feature))
    total_area = min(shape(parcel.geometry).area, sum(item[0] for item in intersections))
    present = bool(intersections)
    zones = sorted({str(item[1].get("FLD_ZONE")) for item in intersections if item[1].get("FLD_ZONE")})
    sfha = any(str(item[1].get("SFHA_TF", "")).casefold() in {"t", "true", "y", "yes", "1"}
               or str(item[1].get("FLD_ZONE", "")).upper().startswith(("A", "V")) for item in intersections)
    floodway = any("floodway" in str(item[1].get("FLOODWAY", "")).casefold()
                   or str(item[1].get("FLOODWAY", "")).casefold() in {"t", "true", "y", "yes"} for item in intersections)
    bfes = [float(item[1]["STATIC_BFE"]) for item in intersections
            if item[1].get("STATIC_BFE") not in (None, "", -9999)]
    source_citations = [
        citation("fema_nfhl", feature_id=str(attrs.get("OBJECTID")) if attrs.get("OBJECTID") is not None else None,
                 finding=f"FEMA flood feature intersects parcel: zone {attrs.get('FLD_ZONE', 'not specified')}.")
        for _, attrs, _ in intersections
    ]
    if not source_citations:
        source_citations = [citation("fema_nfhl", feature_id=None, finding="Complete FEMA query returned no intersecting features.")]
    percent = calculate_affected_parcel_percent(total_area, shape(parcel.geometry).area)
    note = [] if bfes else ["Base flood elevation: Not Available From Queried Source."]
    finding = ConstraintFinding(
        constraint_type="FEMA flood",
        status="Verified Present" if present else "Verified Not Present",
        finding=("FEMA mapped flood feature intersects the parcel." if present
                 else "No FEMA mapped flood feature intersected the parcel in the completed query."),
        development_implication="Flood-resistant design and agency review may be required." if present else "No mapped FEMA intersection identified.",
        required_confirmation="Confirm current FEMA mapping and design elevations with qualified professionals.",
        intersection_area_sqft=total_area, affected_parcel_percent=percent,
        source_citations=source_citations, data_quality_notes=[*note, *response.get("warnings", [])],
    )
    return EnvironmentalConstraintResult(
        geometry_crs=parcel.calculation_crs, fema_flood_zones=zones,
        intersects_special_flood_hazard_area=sfha if present else False,
        intersects_regulatory_floodway=floodway if present else False,
        base_flood_elevation_ft=max(bfes) if bfes else None,
        fema_affected_area_sqft=total_area, fema_affected_parcel_percent=percent,
        findings=[finding], sources=source_citations,
        data_quality_notes=[*parcel.warnings, *note, "GIS-derived screening only. A boundary and topographic survey may be required."],
        warnings=response.get("warnings", []),
        overall_status="Verified" if response.get("cache_status") == "fresh" else "Partially Verified",
    )
