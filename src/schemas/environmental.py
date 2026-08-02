from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.property_rules import SourceCitation


ConstraintStatus = Literal[
    "Verified Present", "Verified Not Present", "Not Verified",
    "Source Unavailable", "Requires Review", "Not Applicable",
]
OverallEnvironmentalStatus = Literal[
    "Verified", "Partially Verified", "Not Verified",
    "Requires Review", "Source Unavailable",
]


class EnvironmentalSourceCitation(SourceCitation):
    agency: str
    layer_name: str
    feature_id: str | None = None
    valid_as_of: str | None = None
    query_type: str


class ConstraintFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    constraint_type: str
    status: ConstraintStatus
    finding: str
    development_implication: str
    required_confirmation: str
    intersection_area_sqft: float | None = Field(default=None, ge=0)
    affected_parcel_percent: float | None = Field(default=None, ge=0, le=100)
    distance_ft: float | None = Field(default=None, ge=0)
    source_citations: list[EnvironmentalSourceCitation] = Field(default_factory=list)
    data_quality_notes: list[str] = Field(default_factory=list)


class EnvironmentalConstraintResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parcel_id: str | None = None
    analysis_date: date = Field(default_factory=date.today)
    geometry_source: str | None = None
    geometry_crs: str | None = None
    fema_flood_zones: list[str] = Field(default_factory=list)
    intersects_special_flood_hazard_area: bool | None = None
    intersects_regulatory_floodway: bool | None = None
    base_flood_elevation_ft: float | None = None
    fema_affected_area_sqft: float | None = Field(default=None, ge=0)
    fema_affected_parcel_percent: float | None = Field(default=None, ge=0, le=100)
    njdep_flood_hazard_area: bool | None = None
    njdep_flood_affected_area_sqft: float | None = Field(default=None, ge=0)
    njdep_flood_affected_parcel_percent: float | None = Field(default=None, ge=0, le=100)
    wetlands_intersection: bool | None = None
    wetlands_transition_area_intersection: bool | None = None
    wetlands_affected_area_sqft: float | None = Field(default=None, ge=0)
    waterfront_development_area: bool | None = None
    coastal_zone: bool | None = None
    stormwater_review_likely: bool | None = None
    contaminated_site_intersection: bool | None = None
    nearest_contaminated_site_distance_ft: float | None = Field(default=None, ge=0)
    nearest_contaminated_site_name: str | None = None
    nearest_contaminated_site_id: str | None = None
    groundwater_contamination_flag: bool | None = None
    local_historic_district_status: str | None = None
    local_landmark_status: str | None = None
    state_register_status: str | None = None
    national_register_status: str | None = None
    eligible_historic_resource_status: str | None = None
    nearest_historic_resource_distance_ft: float | None = Field(default=None, ge=0)
    environmental_permits_likely: list[str] = Field(default_factory=list)
    agency_reviews_required: list[str] = Field(default_factory=list)
    professional_reviews_required: list[str] = Field(default_factory=list)
    findings: list[ConstraintFinding] = Field(default_factory=list)
    sources: list[EnvironmentalSourceCitation] = Field(default_factory=list)
    data_quality_notes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    valid_as_of: date | None = None
    overall_status: OverallEnvironmentalStatus = "Not Verified"
