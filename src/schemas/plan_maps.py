from __future__ import annotations

from typing import Literal, Any

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.property_rules import SourceCitation


class PlanMapControlPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    control_point_id: str
    pdf_x: float
    pdf_y: float
    projected_x: float
    projected_y: float
    reference_source_id: str
    reference_feature_id: str | None = None
    description: str
    residual_ft: float | None = None
    reviewer_status: Literal["accepted", "rejected", "pending"]
    notes: list[str] = Field(default_factory=list)


class SpatialApplicabilityCriterion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    criterion_type: Literal["any_intersection", "centroid_within", "majority_area", "entire_parcel", "listed_parcels", "mapped_corner_location", "custom"]
    controlling_text: str
    controlling_section: str
    citations: list[SourceCitation] = Field(default_factory=list)
    implementation_notes: list[str] = Field(default_factory=list)


class PlanMapRuleFeature(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feature_id: str
    geometry: dict
    rule_type: str
    value: float | str | None = None
    unit: str | None = None
    street_name: str | None = None
    conditions: list[str] = Field(default_factory=list)
    citation: SourceCitation


class PlanMapRuleLayer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: str
    map_number: str
    map_title: str
    controlling_document_id: str
    source_pdf_pages: list[int]
    document_checksum: str
    derivation_method: Literal[
        "official_gis",
        "pdf_vector",
        "georeferenced_pdf",
        "reviewed_manual_digitization",
    ]
    qa_status: Literal["verified", "review_required"]
    applicability_criterion: str | None = None
    features: list[PlanMapRuleFeature] = Field(default_factory=list)


class ParcelFrontage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    street_name: str
    geometry: dict
    existing_curb_to_property_line_ft: float | None = None
    source_verified: bool = False


class FrontageSidewalkRequirement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    frontage_street: str
    frontage_id: str | None = None
    street_name: str | None = None
    matched_map_segment_ids: list[str] = Field(default_factory=list)
    match_status: Literal["resolved", "multiple_consistent", "conflicting", "not_mapped", "unresolved"] | None = None
    required_facade_to_curb_width_ft: float | None = None
    required_front_setback_ft: float | None = None
    map_feature_id: str | None = None
    overlap_length_ft: float | None = None
    frontage_length_ft: float | None = None
    coverage_ratio: float | None = None
    qa_status: Literal["verified", "review_required"] = "review_required"
    spatial_status: Literal[
        "resolved", "not_mapped", "partially_intersecting", "query_failed"
    ]
    citation: SourceCitation | None = None
    warnings: list[str] = Field(default_factory=list)


class SidewalkRequirementResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["verified", "conditional", "not_mapped", "unresolved"]
    frontages: list[FrontageSidewalkRequirement]


class MapEligibilityResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    spatial_status: Literal[
        "eligible", "not_eligible", "partially_intersecting", "unresolved"
    ]
    matched_feature_ids: list[str] = Field(default_factory=list)
    criterion_used: str | None = None
    intersection_area_sqft: float | None = None
    parcel_area_sqft: float | None = None
    intersection_ratio: float | None = None
    qa_status: Literal["verified", "review_required"] = "review_required"
    conditions: list[str] = Field(default_factory=list)
    applicable_rule: str
    citations: list[SourceCitation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class BonusEligibilityResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    map_eligible: bool | None = None
    lot_area_eligible: bool | None = None
    sidewalk_eligible: bool | None = None
    use_eligible: bool | None = None
    design_eligible: bool | None = None
    final_status: Literal[
        "eligible", "potentially_eligible", "not_eligible", "unresolved"
    ]
    base_max_stories: int | None = None
    base_max_height_ft: float | None = None
    bonus_max_stories: int | None = None
    bonus_max_height_ft: float | None = None
    bonus_additional_stories: int | None = None
    bonus_additional_height_ft: float | None = None
    final_bonus_max_stories: int | None = None
    final_bonus_max_height_ft: float | None = None
    conditions: list[str] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)
