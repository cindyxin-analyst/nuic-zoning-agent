from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.property_rules import SourceCitation


DecisionStatus = Literal[
    "Verified Approved", "Verified Approved With Conditions", "Verified Denied",
    "Verified Withdrawn", "Verified Dismissed", "Verified Continued",
    "Not Verified", "Conflicting Records", "Source Unavailable",
]
ExtractionStatus = Literal[
    "Validated", "Partially Validated", "Requires Manual Review",
    "Failed", "Source Unavailable",
]


class PlanningSourceCitation(SourceCitation):
    case_number: str | None = None
    board: str | None = None
    document_type: str
    authority_role: str
    decision_date: date | None = None


class NumericFieldLineage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: float | int
    unit: str | None = None
    source_document_id: str
    source_page: int | None = Field(default=None, ge=1)
    source_section: str | None = None
    source_excerpt: str
    verification_status: str


class PrecedentReliefRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relief_type: str
    ordinance_section: str | None = None
    required_standard: float | str | None = None
    proposed_standard: float | str | None = None
    difference: float | str | None = None
    unit: str | None = None
    reason: str | None = None
    source_document_id: str
    source_page: int | None = Field(default=None, ge=1)
    source_section: str | None = None
    source_excerpt: str
    verification_status: str


class ApprovalCondition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    condition_text: str
    condition_category: str | None = None
    responsible_agency: str | None = None
    timing: str | None = None
    source_document_id: str
    source_page: int | None = Field(default=None, ge=1)
    source_section: str | None = None
    source_excerpt: str
    verification_status: str


class PrecedentSourceDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    case_id: str
    document_type: str
    title: str
    official_url_internal: str | None = Field(default=None, exclude=True)
    publication_date: date | None = None
    retrieved_at: datetime | None = None
    content_hash: str | None = None
    page_count: int | None = Field(default=None, ge=0)
    authority_role: str
    is_final_decision_document: bool = False
    source_status: str
    is_draft: bool = False
    case_number: str | None = None
    address: str | None = None
    block: str | None = None
    lots: list[str] = Field(default_factory=list)
    board_type: str | None = None
    decision_language: str | None = None
    adoption_date: date | None = None
    supersedes_document_id: str | None = None


class CrossDocumentConflict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field_name: str
    candidate_values: list[str | int | float]
    source_document_ids: list[str]
    resolution_status: str
    resolved_value: str | int | float | None = None
    reason: str


class PrecedentCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    case_number: str | None = None
    source_jurisdiction: str = "Jersey City, New Jersey"
    municipality: str = "Jersey City"
    address: str | None = None
    normalized_address: str | None = None
    block: str | None = None
    lots: list[str] = Field(default_factory=list)
    latitude: float | None = None
    longitude: float | None = None
    geometry: dict | None = None
    geometry_crs: str | None = None
    board_type: str | None = None
    application_type: str | None = None
    application_date: date | None = None
    hearing_dates: list[date] = Field(default_factory=list)
    decision_date: date | None = None
    zoning_district: str | None = None
    redevelopment_plan: str | None = None
    overlay_zones: list[str] = Field(default_factory=list)
    historic_status: str | None = None
    existing_use: list[str] = Field(default_factory=list)
    proposed_use: list[str] = Field(default_factory=list)
    lot_area_sqft: float | None = Field(default=None, ge=0)
    lot_width_ft: float | None = Field(default=None, ge=0)
    lot_depth_ft: float | None = Field(default=None, ge=0)
    proposed_units: int | None = Field(default=None, ge=0)
    proposed_units_initial: int | None = Field(default=None, ge=0)
    proposed_stories: float | None = Field(default=None, ge=0)
    proposed_height_ft: float | None = Field(default=None, ge=0)
    proposed_gfa_sqft: float | None = Field(default=None, ge=0)
    proposed_lot_coverage_percent: float | None = Field(default=None, ge=0, le=100)
    proposed_building_coverage_percent: float | None = Field(default=None, ge=0, le=100)
    proposed_parking_spaces: int | None = Field(default=None, ge=0)
    proposed_bicycle_spaces: int | None = Field(default=None, ge=0)
    proposed_commercial_sqft: float | None = Field(default=None, ge=0)
    requested_variances: list[PrecedentReliefRequest] = Field(default_factory=list)
    requested_deviations: list[PrecedentReliefRequest] = Field(default_factory=list)
    requested_waivers: list[PrecedentReliefRequest] = Field(default_factory=list)
    staff_recommendation: str | None = None
    staff_recommendation_status: str | None = None
    final_decision: str | None = None
    final_decision_status: DecisionStatus = "Not Verified"
    approval_conditions: list[ApprovalCondition] = Field(default_factory=list)
    source_documents: list[PrecedentSourceDocument] = Field(default_factory=list)
    source_citations: list[PlanningSourceCitation] = Field(default_factory=list)
    numeric_lineage: dict[str, NumericFieldLineage] = Field(default_factory=dict)
    conflicts: list[CrossDocumentConflict] = Field(default_factory=list)
    extraction_status: ExtractionStatus = "Requires Manual Review"
    extraction_confidence: Literal["high", "medium", "low"] = "low"
    validation_warnings: list[str] = Field(default_factory=list)
    valid_as_of: date | None = None
    indexed_at: datetime | None = None
    superseded: bool = False


class PrecedentMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    case_number: str | None = None
    similarity_score: float = Field(ge=0, le=100)
    similarity_band: Literal[
        "Highly Comparable", "Moderately Comparable",
        "Limited Comparability", "Not Comparable",
    ]
    similarity_reasons: list[str] = Field(default_factory=list)
    material_differences: list[str] = Field(default_factory=list)
    distance_ft: float | None = Field(default=None, ge=0)
    decision_recency_days: int | None = Field(default=None, ge=0)
    precedent_case: PrecedentCase


class PrecedentPatternSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    common_variances: list[str] = Field(default_factory=list)
    common_deviations: list[str] = Field(default_factory=list)
    common_waivers: list[str] = Field(default_factory=list)
    common_approval_conditions: list[str] = Field(default_factory=list)
    common_staff_concerns: list[str] = Field(default_factory=list)
    common_plan_modifications: list[str] = Field(default_factory=list)
    verified_comparable_cases: int = 0
    approved_cases: int = 0
    denied_cases: int = 0
    data_limitations: list[str] = Field(default_factory=list)
