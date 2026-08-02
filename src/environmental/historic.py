from __future__ import annotations

from typing import Any

from src.environmental.common import attributes, citation
from src.integrations.gis.arcgis_client import ArcGISClient, GISSourceError
from src.schemas.environmental import ConstraintFinding


def get_historic_resource_constraints(
    parcel_geometry: dict[str, Any], *, local_historic_district: str | None = None,
    local_landmark_status: str | None = None, source_crs: str = "EPSG:4326",
    client: ArcGISClient | None = None,
) -> list[ConstraintFinding]:
    findings = [ConstraintFinding(
        constraint_type="Local Historic District",
        status="Verified Present" if local_historic_district else "Verified Not Present",
        finding=(f"Existing zoning pipeline identified local historic district: {local_historic_district}."
                 if local_historic_district else "Existing zoning pipeline did not identify a local historic district."),
        development_implication=("Local historic review may be required." if local_historic_district
                                 else "This does not establish absence of state, national, eligible, landmark, or nearby resources."),
        required_confirmation="Confirm with Jersey City Historic Preservation staff.",
        source_citations=[citation("jersey_city_local_historic", feature_id=None,
                                   finding="Reused existing zoning-pipeline local historic status.")],
    )]
    if local_landmark_status:
        findings.append(ConstraintFinding(
            constraint_type="Local Landmark", status="Verified Present",
            finding=local_landmark_status, development_implication="Local historic review may be required.",
            required_confirmation="Confirm with Jersey City Historic Preservation staff.",
            source_citations=[citation("jersey_city_local_historic", feature_id=None,
                                       finding=local_landmark_status)],
        ))
    try:
        response = (client or ArcGISClient()).query_layer_by_geometry(
            "nj_hpo_historic_resources", parcel_geometry,
            in_sr=int(source_crs.split(":")[-1]), out_sr=3424,
        )
        features = response["features"]
        attrs = [attributes(feature) for feature in features]
        categories = " ".join(str(a.get(k, "")) for a in attrs
                              for k in ("STATUS", "TYPE", "REGISTER", "ELIGIBILITY")).casefold()
        citations = [citation("nj_hpo_historic_resources",
                              feature_id=str(a.get("OBJECTID")) if a.get("OBJECTID") else None,
                              finding=f"NJ HPO mapped resource: {a.get('NAME', 'resource')}.")
                     for a in attrs] or [citation("nj_hpo_historic_resources", feature_id=None,
                                                  finding="Complete NJ HPO query returned no intersecting resource.")]
        for label, token in (("State Register", "state"), ("National Register", "national"),
                             ("Eligible Historic Resource", "eligible")):
            present = token in categories
            findings.append(ConstraintFinding(
                constraint_type=label, status="Verified Present" if present else "Verified Not Present",
                finding=f"{label} {'indicator found' if present else 'indicator not found'} in queried NJ HPO features.",
                development_implication="Historic-resource review may be required." if present else "No mapped indicator identified in this source.",
                required_confirmation="Confirm status and current eligibility with NJ HPO.",
                source_citations=citations,
            ))
    except GISSourceError as exc:
        for label in ("State Register", "National Register", "Eligible Historic Resource"):
            findings.append(ConstraintFinding(
                constraint_type=label, status="Source Unavailable", finding="NJ HPO source unavailable.",
                development_implication="State/federal historic screening is incomplete.",
                required_confirmation="NJ HPO confirmation required.", data_quality_notes=[str(exc)],
            ))
    return findings
