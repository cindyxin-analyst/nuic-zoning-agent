from __future__ import annotations
from datetime import date
from decimal import Decimal
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field
from src.schemas.property_rules import SourceCitation

DISCLAIMER = (
    "GIS-based preliminary screening. Not a boundary survey. Not a topographic "
    "survey. Not an architectural drawing. Not a permit or approval determination."
)


class GeometryEdgeReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    edge_id: str
    edge_type: str
    length_ft: Decimal
    azimuth_degrees: Decimal
    street_name: str | None = None
    street_source: str | None = None
    classification_basis: str
    confidence: str
    geometry: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)


class ParcelGeometryAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parcel_area_sqft: Decimal | None = None
    parcel_perimeter_ft: Decimal | None = None
    minimum_rotated_rectangle_area_sqft: Decimal | None = None
    rectangularity_ratio: Decimal | None = None
    compactness_ratio: Decimal | None = None
    lot_width_ft: Decimal | None = None
    lot_depth_ft: Decimal | None = None
    frontage_length_ft: Decimal | None = None
    rear_boundary_length_ft: Decimal | None = None
    side_boundary_lengths_ft: list[Decimal] = Field(default_factory=list)
    frontage_azimuth_degrees: Decimal | None = None
    parcel_orientation: str | None = None
    frontage_classification: str = "Not Determinable"
    lot_configuration: Literal["Interior","Corner","Through","Corner Through","Flag","Irregular","Multiple Frontage","Not Determinable"] = "Not Determinable"
    is_corner_lot: bool | None = None
    is_through_lot: bool | None = None
    is_flag_lot: bool | None = None
    is_irregular_lot: bool | None = None
    street_facing_edges: list[GeometryEdgeReference] = Field(default_factory=list)
    front_edge: GeometryEdgeReference | None = None
    rear_edge: GeometryEdgeReference | None = None
    side_edges: list[GeometryEdgeReference] = Field(default_factory=list)
    geometry_status: str
    geometry_source: str | None = None
    geometry_crs: str = "EPSG:3424"
    survey_confirmation_required: bool = True
    warnings: list[str] = Field(default_factory=lambda:[DISCLAIMER])
    source_citations: list[SourceCitation] = Field(default_factory=list)


class TopographyResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    property_id: str | None = None
    parcel_geometry_hash: str
    source_id: str | None = None
    source_name: str | None = None
    source_type: str | None = None
    source_date: date | None = None
    source_resolution: str | None = None
    source_crs: str | None = None
    calculation_crs: str = "EPSG:3424"
    sample_count: int = 0
    sampling_method: str | None = None
    min_elevation_ft: Decimal | None = None
    max_elevation_ft: Decimal | None = None
    mean_elevation_ft: Decimal | None = None
    median_elevation_ft: Decimal | None = None
    front_elevation_ft: Decimal | None = None
    rear_elevation_ft: Decimal | None = None
    grade_change_ft: Decimal | None = None
    average_slope_percent: Decimal | None = None
    maximum_sampled_slope_percent: Decimal | None = None
    steep_slope_area_percent: Decimal | None = None
    topography_status: Literal["Verified Public Elevation Screening","Partially Calculated","Not Available","Source Unavailable","Invalid Parcel Geometry","Requires Topographic Survey","Not Calculable"]
    survey_required: bool = True
    source_citations: list[SourceCitation] = Field(default_factory=list)
    data_quality_notes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=lambda:[DISCLAIMER])


class AppliedGeometryRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_id: str
    rule_type: Literal["Front Setback","Rear Setback","Left Side Setback","Right Side Setback","Corner Side Setback","Street Wall","Building Depth","Upper-story Stepback","Maximum Building Coverage","Maximum Lot Coverage","Minimum Open Space","Courtyard","Accessory Structure Separation","Environmental Screening Exclusion","User Geometry Assumption"]
    value: Decimal | str
    unit: str
    applies_to_story_start: int | None = None
    applies_to_story_end: int | None = None
    applies_to_edge_type: str | None = None
    application_method: str
    source_document_id: str | None = None
    source_page: int | None = None
    source_section: str | None = None
    authority_level: str
    verification_status: str
    calculation_effect: str
    warnings: list[str] = Field(default_factory=list)


class GeometryAssumption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assumption_id: str
    field_name: str
    value: Decimal | str | int | bool
    unit: str
    source_type: Literal["Verified Parcel Fact","Verified Zoning Rule","GIS-Derived Screening","Administrator Assumption","User-Provided Assumption","Approval-Dependent Hypothetical"]
    source_note: str
    editable: bool
    verified: bool
    scenario_specific: bool


class StoryEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    story_number: int
    story_label: str
    base_geometry: dict[str,Any] | None = None
    result_geometry: dict[str,Any] | None = None
    applied_front_setback_ft: Decimal | None = None
    applied_rear_setback_ft: Decimal | None = None
    applied_side_setbacks_ft: list[Decimal] = Field(default_factory=list)
    applied_stepbacks: list[AppliedGeometryRule] = Field(default_factory=list)
    gross_envelope_area_sqft: Decimal | None = None
    excluded_area_sqft: Decimal | None = None
    net_envelope_area_sqft: Decimal | None = None
    height_band_start_ft: Decimal | None = None
    height_band_end_ft: Decimal | None = None
    calculation_status: str
    warnings: list[str] = Field(default_factory=list)
    source_citations: list[SourceCitation] = Field(default_factory=list)


class BuildableEnvelopeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str
    calculation_status: str
    parcel_geometry: dict[str,Any] | None = None
    ground_floor_envelope_geometry: dict[str,Any] | None = None
    story_envelopes: list[StoryEnvelope] = Field(default_factory=list)
    estimated_ground_footprint_sqft: Decimal | None = None
    estimated_total_gross_envelope_sqft: Decimal | None = None
    estimated_gfa_by_story: dict[str,Decimal] = Field(default_factory=dict)
    lot_coverage_percent: Decimal | None = None
    building_coverage_percent: Decimal | None = None
    open_space_area_sqft: Decimal | None = None
    courtyard_area_sqft: Decimal | None = None
    excluded_area_sqft: Decimal | None = None
    geometry_assumptions: list[GeometryAssumption] = Field(default_factory=list)
    applied_rules: list[AppliedGeometryRule] = Field(default_factory=list)
    missing_geometry_inputs: list[str] = Field(default_factory=list)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=lambda:[DISCLAIMER])


class AccessoryEnvelopeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    calculation_status: str
    geometry: dict[str,Any] | None = None
    estimated_area_sqft: Decimal | None = None
    side_setback_ft: Decimal | None = None
    rear_setback_ft: Decimal | None = None
    maximum_height_ft: Decimal | None = None
    maximum_stories: int | None = None
    principal_building_separation_status: str = "Not Calculable"
    lot_coverage_interaction: str = "Requires Review"
    parking_exemption_context: str | None = None
    warnings: list[str] = Field(default_factory=list)


class PreliminaryMassingResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str
    massing_status: str
    parcel_outline: dict[str,Any] | None = None
    ground_envelope: dict[str,Any] | None = None
    story_volumes: list[dict[str,Any]] = Field(default_factory=list)
    accessory_volumes: list[dict[str,Any]] = Field(default_factory=list)
    estimated_building_height_ft: Decimal | None = None
    estimated_story_count: int | None = None
    estimated_footprint_sqft: Decimal | None = None
    estimated_gross_envelope_sqft: Decimal | None = None
    view_metadata: dict[str,Any] = Field(default_factory=dict)
    legend_items: list[dict[str,str]] = Field(default_factory=list)
    geometry_assumptions: list[GeometryAssumption] = Field(default_factory=list)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=lambda:[DISCLAIMER])
