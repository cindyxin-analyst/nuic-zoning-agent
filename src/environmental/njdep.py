from __future__ import annotations

from typing import Any

from shapely.geometry import shape

from src.environmental.common import attributes, citation, feature_geometry
from src.integrations.gis.arcgis_client import ArcGISClient, GISSourceError
from src.schemas.environmental import ConstraintFinding
from src.spatial.environmental_geometry import (
    EnvironmentalGeometryError, calculate_affected_parcel_percent,
    calculate_distance_ft, calculate_intersection_area, normalize_geometry,
    project_environmental_geometry,
)


LAYER_FIELDS = {
    "njdep_flood_hazard": "Flood Hazard Area",
    "njdep_wetlands": "Wetlands",
    "njdep_wetlands_transition": "Wetlands Transition Area",
    "njdep_waterfront": "Waterfront Development Area",
    "njdep_coastal": "Coastal Regulated Area",
    "njdep_stormwater": "Stormwater Review Trigger",
    "njdep_groundwater_contamination": "Groundwater Contamination",
}


def _layer_finding(client: ArcGISClient, source_id: str, parcel_original: dict[str, Any],
                   parcel_projected: dict[str, Any], source_crs: str) -> ConstraintFinding:
    label = LAYER_FIELDS[source_id]
    try:
        result = client.query_layer_by_geometry(source_id, parcel_original,
            in_sr=int(source_crs.split(":")[-1]), out_sr=3424)
        areas = []
        citations = []
        for feature in result["features"]:
            geometry = feature_geometry(feature)
            if geometry is None: continue
            area = calculate_intersection_area(parcel_projected, geometry)
            if area > 0:
                areas.append(area)
                attrs = attributes(feature)
                citations.append(citation(source_id, feature_id=str(attrs.get("OBJECTID"))
                    if attrs.get("OBJECTID") is not None else None,
                    finding=f"{label} feature intersects parcel."))
        present = bool(areas)
        if not citations:
            citations = [citation(source_id, feature_id=None,
                                  finding=f"Complete {label} query returned no intersecting features.")]
        total = min(shape(parcel_projected).area, sum(areas))
        return ConstraintFinding(
            constraint_type=label,
            status="Verified Present" if present else "Verified Not Present",
            finding=f"{label} {'intersects' if present else 'does not intersect'} the parcel in the completed query.",
            development_implication=f"{label} review may be required." if present else "No mapped intersection identified.",
            required_confirmation="Confirm with NJDEP and a qualified environmental professional.",
            intersection_area_sqft=total,
            affected_parcel_percent=calculate_affected_parcel_percent(total, shape(parcel_projected).area),
            source_citations=citations, data_quality_notes=result.get("warnings", []),
        )
    except (GISSourceError, EnvironmentalGeometryError) as exc:
        return ConstraintFinding(
            constraint_type=label, status="Source Unavailable",
            finding=f"{label} source unavailable.", development_implication="This constraint could not be screened.",
            required_confirmation="Agency confirmation required.", data_quality_notes=[str(exc)],
        )


def get_njdep_environmental_constraints(
    parcel_geometry: dict[str, Any], *, source_crs: str = "EPSG:4326",
    client: ArcGISClient | None = None,
) -> list[ConstraintFinding]:
    try:
        normalized = normalize_geometry(parcel_geometry, source_crs=source_crs)
    except EnvironmentalGeometryError as exc:
        return [ConstraintFinding(
            constraint_type=label, status="Not Verified", finding="Invalid parcel geometry.",
            development_implication="Screening unavailable.", required_confirmation="Provide valid parcel geometry.",
            data_quality_notes=[str(exc)],
        ) for label in LAYER_FIELDS.values()]
    resolved = client or ArcGISClient()
    return [
        _layer_finding(resolved, source_id, parcel_geometry, normalized.geometry, source_crs)
        for source_id in LAYER_FIELDS
    ]


def get_contaminated_site_constraints(
    parcel_geometry: dict[str, Any], search_radius_ft: float = 1000, *,
    source_crs: str = "EPSG:4326", client: ArcGISClient | None = None,
) -> ConstraintFinding:
    try:
        normalized = normalize_geometry(parcel_geometry, source_crs=source_crs)
        result = (client or ArcGISClient()).query_layer_by_distance(
            "njdep_contaminated_sites", parcel_geometry, search_radius_ft,
            in_sr=int(source_crs.split(":")[-1]), out_sr=3424,
        )
        candidates = []
        for feature in result["features"]:
            geometry = feature_geometry(feature)
            if geometry is None: continue
            distance = calculate_distance_ft(normalized.geometry, geometry)
            candidates.append((distance, feature))
        if not candidates:
            return ConstraintFinding(
                constraint_type="Known Contaminated Sites", status="Verified Not Present",
                finding=f"No listed site found within {search_radius_ft:g} feet in the completed query.",
                development_implication="No nearby listed site identified; this is not a site-condition certification.",
                required_confirmation="A Phase I ESA may still be appropriate based on project scope.",
                source_citations=[citation("njdep_contaminated_sites", feature_id=None,
                                           finding="Complete distance query returned no listed sites.",
                                           query_type="distance")],
            )
        distance, nearest = min(candidates, key=lambda item: item[0])
        attrs = attributes(nearest)
        intersects = distance == 0
        site_id = attrs.get("SITE_ID") or attrs.get("OBJECTID")
        site_name = attrs.get("SITE_NAME") or attrs.get("NAME") or "Unnamed listed site"
        wording = (
            "Official mapped contaminated-site feature intersects the subject parcel."
            if intersects else
            "Nearby listed environmental site identified. This does not establish contamination on the subject parcel."
        )
        return ConstraintFinding(
            constraint_type="Known Contaminated Sites", status="Verified Present",
            finding=wording, development_implication="A Phase I Environmental Site Assessment may be appropriate.",
            required_confirmation="Confirm parcel linkage and environmental conditions with NJDEP and an environmental professional.",
            distance_ft=distance,
            source_citations=[citation("njdep_contaminated_sites", feature_id=str(site_id) if site_id else None,
                                       finding=f"{site_name}; distance {distance:.1f} ft.", query_type="distance")],
            data_quality_notes=["Intersection means mapped geometry overlap; nearby status does not establish subject-parcel contamination."],
        )
    except (GISSourceError, EnvironmentalGeometryError) as exc:
        return ConstraintFinding(
            constraint_type="Known Contaminated Sites", status="Source Unavailable",
            finding="Contaminated-site source unavailable.", development_implication="Environmental screening is incomplete.",
            required_confirmation="Agency confirmation and professional review required.", data_quality_notes=[str(exc)],
        )
