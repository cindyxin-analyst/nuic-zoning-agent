from __future__ import annotations

from datetime import date
from typing import Any

from src.environmental.fema import get_fema_flood_constraints
from src.environmental.historic import get_historic_resource_constraints
from src.environmental.njdep import (
    get_contaminated_site_constraints, get_njdep_environmental_constraints,
)
from src.integrations.gis.arcgis_client import ArcGISClient
from src.schemas.development_scenario import DevelopmentRisk, RiskAudience
from src.schemas.environmental import ConstraintFinding, EnvironmentalConstraintResult
from src.schemas.development_analysis import DevelopmentAnalysis


def derive_environmental_review_requirements(
    environmental_constraints: EnvironmentalConstraintResult | list[ConstraintFinding],
) -> tuple[list[str], list[str], list[str]]:
    findings = (
        environmental_constraints.findings
        if isinstance(environmental_constraints, EnvironmentalConstraintResult)
        else environmental_constraints
    )
    permits: list[str] = []
    agencies: list[str] = []
    professionals: list[str] = []
    mapping = {
        "FEMA flood": ("FEMA flood design considerations may be required", "Local floodplain administrator confirmation required", "Civil engineer review may be appropriate"),
        "Flood Hazard Area": ("NJDEP flood hazard review may be required", "NJDEP confirmation required", "Civil/environmental engineer review may be appropriate"),
        "Wetlands": ("Wetlands review may be required", "NJDEP confirmation required", "Wetlands specialist review may be appropriate"),
        "Wetlands Transition Area": ("Wetlands transition-area review may be required", "NJDEP confirmation required", "Wetlands specialist review may be appropriate"),
        "Waterfront Development Area": ("Waterfront development permit review may be required", "NJDEP confirmation required", "Environmental counsel/engineer review may be appropriate"),
        "Coastal Regulated Area": ("Coastal review may be required", "NJDEP confirmation required", "Coastal/environmental professional review may be appropriate"),
        "Stormwater Review Trigger": ("Stormwater review may be required", "Municipal/NJDEP confirmation required", "Civil engineer review may be appropriate"),
        "Known Contaminated Sites": ("Environmental site assessment may be appropriate", "NJDEP records confirmation required", "Phase I Environmental Site Assessment may be appropriate"),
        "Local Historic District": ("Historic preservation review may be required", "Jersey City HPO confirmation required", "Historic preservation professional review may be appropriate"),
        "State Register": ("Historic-resource review may be required", "NJ HPO confirmation required", "Historic preservation professional review may be appropriate"),
        "National Register": ("Historic-resource review may be required", "NJ HPO confirmation required", "Historic preservation professional review may be appropriate"),
        "Eligible Historic Resource": ("Historic-resource review may be required", "NJ HPO confirmation required", "Historic preservation professional review may be appropriate"),
    }
    for finding in findings:
        if finding.status != "Verified Present" or finding.constraint_type not in mapping:
            continue
        permit, agency, professional = mapping[finding.constraint_type]
        permits.append(permit); agencies.append(agency); professionals.append(professional)
    return list(dict.fromkeys(permits)), list(dict.fromkeys(agencies)), list(dict.fromkeys(professionals))


def environmental_scenario_risks(
    result: EnvironmentalConstraintResult, *, scenario_name: str = "By-right",
) -> list[DevelopmentRisk]:
    risks = []
    present = [finding for finding in result.findings if finding.status == "Verified Present"]
    unavailable = [finding for finding in result.findings if finding.status in {"Source Unavailable", "Not Verified"}]
    if present:
        risks.append(DevelopmentRisk(
            code="ENVIRONMENTAL_SCREENING_PRESENT", category="site_constraint",
            severity="high" if scenario_name.casefold() == "upside" else "medium",
            title="Environmental/site constraints identified",
            message="Verified GIS screening findings may affect design and agency review but do not alter verified zoning rights.",
            resolution="Evaluate avoidance, mitigation, and agency confirmation before relying on affected areas.",
            affected_outputs=["scenario feasibility risk"], audience=RiskAudience.DECISION_MAKER,
        ))
    if unavailable:
        risks.append(DevelopmentRisk(
            code="ENVIRONMENTAL_DATA_INCOMPLETE", category="site_constraint",
            severity="medium", title="Environmental screening incomplete",
            message="One or more environmental sources were unavailable; absence of a finding must not be interpreted as No.",
            resolution="Repeat source queries or obtain agency/professional confirmation.",
            affected_outputs=["scenario feasibility risk"], audience=RiskAudience.DECISION_MAKER,
        ))
    return risks


def analyze_environmental_constraints(
    parcel_geometry: dict[str, Any], *, parcel_id: str | None = None,
    geometry_source: str = "official parcel GIS", source_crs: str = "EPSG:4326",
    local_historic_district: str | None = None, local_landmark_status: str | None = None,
    client: ArcGISClient | None = None,
) -> EnvironmentalConstraintResult:
    resolved_client = client or ArcGISClient()
    fema = get_fema_flood_constraints(parcel_geometry, source_crs=source_crs, client=resolved_client)
    njdep = get_njdep_environmental_constraints(parcel_geometry, source_crs=source_crs, client=resolved_client)
    contaminated = get_contaminated_site_constraints(
        parcel_geometry, source_crs=source_crs, client=resolved_client
    )
    historic = get_historic_resource_constraints(
        parcel_geometry, source_crs=source_crs, local_historic_district=local_historic_district,
        local_landmark_status=local_landmark_status, client=resolved_client,
    )
    findings = [*fema.findings, *njdep, contaminated, *historic]
    by_type = {item.constraint_type: item for item in findings}
    def value(label: str) -> bool | None:
        finding = by_type.get(label)
        if not finding or finding.status in {"Source Unavailable", "Not Verified", "Requires Review"}:
            return None
        return finding.status == "Verified Present"
    permits, agencies, professionals = derive_environmental_review_requirements(findings)
    source_map = {source.source_id: source for item in findings for source in item.source_citations}
    statuses = {item.status for item in findings}
    overall = (
        "Source Unavailable" if statuses == {"Source Unavailable"}
        else "Requires Review" if "Requires Review" in statuses
        else "Partially Verified" if statuses & {"Source Unavailable", "Not Verified"}
        else "Verified"
    )
    contaminated_attrs = contaminated.source_citations[0] if contaminated.source_citations else None
    return EnvironmentalConstraintResult(
        parcel_id=parcel_id, analysis_date=date.today(), geometry_source=geometry_source,
        geometry_crs="EPSG:3424", fema_flood_zones=fema.fema_flood_zones,
        intersects_special_flood_hazard_area=fema.intersects_special_flood_hazard_area,
        intersects_regulatory_floodway=fema.intersects_regulatory_floodway,
        base_flood_elevation_ft=fema.base_flood_elevation_ft,
        fema_affected_area_sqft=fema.fema_affected_area_sqft,
        fema_affected_parcel_percent=fema.fema_affected_parcel_percent,
        njdep_flood_hazard_area=value("Flood Hazard Area"),
        njdep_flood_affected_area_sqft=by_type.get("Flood Hazard Area").intersection_area_sqft if by_type.get("Flood Hazard Area") else None,
        njdep_flood_affected_parcel_percent=by_type.get("Flood Hazard Area").affected_parcel_percent if by_type.get("Flood Hazard Area") else None,
        wetlands_intersection=value("Wetlands"),
        wetlands_transition_area_intersection=value("Wetlands Transition Area"),
        wetlands_affected_area_sqft=by_type.get("Wetlands").intersection_area_sqft if by_type.get("Wetlands") else None,
        waterfront_development_area=value("Waterfront Development Area"),
        coastal_zone=value("Coastal Regulated Area"), stormwater_review_likely=value("Stormwater Review Trigger"),
        contaminated_site_intersection=(
            contaminated.distance_ft == 0 if contaminated.status == "Verified Present" else
            False if contaminated.status == "Verified Not Present" else None
        ),
        nearest_contaminated_site_distance_ft=contaminated.distance_ft,
        nearest_contaminated_site_name=(contaminated_attrs.excerpt.split(";")[0] if contaminated_attrs else None),
        nearest_contaminated_site_id=contaminated_attrs.feature_id if contaminated_attrs else None,
        groundwater_contamination_flag=value("Groundwater Contamination"),
        local_historic_district_status=by_type.get("Local Historic District").status if by_type.get("Local Historic District") else None,
        local_landmark_status=by_type.get("Local Landmark").status if by_type.get("Local Landmark") else None,
        state_register_status=by_type.get("State Register").status if by_type.get("State Register") else None,
        national_register_status=by_type.get("National Register").status if by_type.get("National Register") else None,
        eligible_historic_resource_status=by_type.get("Eligible Historic Resource").status if by_type.get("Eligible Historic Resource") else None,
        environmental_permits_likely=permits, agency_reviews_required=agencies,
        professional_reviews_required=professionals, findings=findings,
        sources=list(source_map.values()),
        data_quality_notes=list(dict.fromkeys([
            *fema.data_quality_notes,
            "GIS-derived screening only. A boundary and topographic survey may be required.",
        ])),
        warnings=list(dict.fromkeys(fema.warnings)), overall_status=overall,
    )


def attach_environmental_constraints(
    analysis: DevelopmentAnalysis, result: EnvironmentalConstraintResult,
) -> DevelopmentAnalysis:
    """Attach screening without changing verified zoning/envelope fields."""
    return analysis.model_copy(update={
        "environmental_constraints": result,
        "development_risks": [
            *analysis.development_risks,
            *environmental_scenario_risks(result),
        ],
        "development_scenario": (
            analysis.development_scenario.model_copy(update={
                "environmental_risks": environmental_scenario_risks(result)
            })
            if analysis.development_scenario else None
        ),
    })
