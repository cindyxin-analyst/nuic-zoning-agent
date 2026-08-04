from __future__ import annotations

from enum import Enum
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from src.schemas.development_scenario import (
    DevelopmentRisk,
    DevelopmentScenarioInputs,
    DevelopmentScenarioResult,
)
from src.schemas.development_options import DevelopmentOptionsResult
from src.schemas.environmental import EnvironmentalConstraintResult
from src.schemas.planning_precedent import PrecedentMatch, PrecedentPatternSummary
from src.schemas.approval_path import (
    AgencyReviewRequirement, ApprovalPathResult, BuildingCodeScreeningResult,
    UtilityReviewResult,
)
from src.schemas.financial import FinancialFeasibilityResult


FindingStatus = Literal[
    "permitted", "conditional", "prohibited", "unknown", "requires_review"
]
ConfidenceLevel = Literal["high", "medium", "low"]
FORBIDDEN_PUBLIC_KEYS = frozenset(
    {
        "raw_score",
        "internal_score",
        "applied_caps",
        "points_awarded",
        "candidate_assertions",
        "raw_assertions",
        "internal_trace",
        "validation_trace",
        "prompt",
        "chain_of_thought",
        "selection_candidates",
    }
)


def _reject_internal_keys(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            if str(key).casefold() in FORBIDDEN_PUBLIC_KEYS:
                raise ValueError(f"Internal field {key!r} is forbidden at {path}.")
            _reject_internal_keys(nested, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, nested in enumerate(value):
            _reject_internal_keys(nested, f"{path}[{index}]")


class PropertySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_address: str
    normalized_address: str
    block: str | None = None
    lot: str | None = None
    lot_area_sqft: float | None = None
    lot_width_ft: float | None = None
    lot_depth_ft: float | None = None
    parcel_verified: bool

    def __getitem__(self, key: str) -> Any:
        return getattr(self, key)


class ApplicableDocumentSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    title: str
    status: str | None = None
    relationship_status: str | None = None
    official_url: str | None = None


class RedevelopmentPlanSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    name: str
    subdistrict: str | None = None
    status: str
    official_url: str | None = None


class ApplicableZoningSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_zoning: str
    redevelopment_plan: RedevelopmentPlanSummary | str
    subdistrict: str | None = None
    historic_district: str
    overlay: list[str] | str
    applicable_amendments: list[ApplicableDocumentSummary] = Field(default_factory=list)
    unresolved_document_issues: list[str] = Field(default_factory=list)

    def __getitem__(self, key: str) -> Any:
        return getattr(self, key)


class DevelopmentSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str | None = None
    document_id: str | None = None
    document: str
    section: str | None = None
    page: int | None = None
    excerpt: str | None = None
    # Kept for backend currency/checksum acquisition, excluded from every
    # public serialization used by the property-answer UI.
    official_url: str | None = Field(default=None, exclude=True)
    table_number: str | None = None
    page_end: int | None = None
    raw_excerpt: str | None = None
    normalized_table_excerpt: str | None = None
    supports: list[str] = Field(default_factory=list)
    section_id: str | None = None
    chunk_ids: list[str] = Field(default_factory=list)
    publisher: str | None = None
    authority_role: str | None = None
    chapter: str | None = None
    article: str | None = None
    section_number: str | None = None
    section_title: str | None = None
    full_applicable_content: str | None = None
    verification_status: str | None = None
    valid_as_of: date | None = None
    source_type: str | None = None
    display_mode: Literal[
        "Full Applicable Web Section", "Short PDF Citation", "Parcel Data Summary", "Official Guidance"
    ] | None = None
    source_group: str | None = None


class DevelopmentFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str
    finding: str
    status: FindingStatus
    value: Any | None = None
    unit: str | None = None
    source_document: str | None = None
    section: str | None = None
    page: int | None = None
    excerpt: str | None = None
    official_url: str | None = None
    confidence: ConfidenceLevel
    requires_human_review: bool = False
    notes: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    land_use_area: str | None = None
    applicability: Literal["applicable", "candidate", "not_applicable", "unknown"] | None = None
    display_status: Literal[
        "verified", "verified_conditional", "not_regulated", "not_applicable",
        "not_found", "requires_review",
    ] | None = None
    rule_verified: bool = False
    parcel_application_verified: bool = False
    conditions: list[str] = Field(default_factory=list)
    missing_dependencies: list[str] = Field(default_factory=list)


class LandUseAreaSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    area_id: str | None = None
    area_name: str
    applicability: Literal["applicable", "candidate", "not_applicable", "unknown"]
    applicability_basis: str
    permitted_uses: list[DevelopmentFinding] = Field(default_factory=list)
    standards: list[DevelopmentFinding] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)


class DevelopmentCalculation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    value: float | int | None = None
    unit: str | None = None
    formula: str | None = None
    inputs: dict[str, Any] = Field(default_factory=dict)
    status: Literal["calculated", "not_calculable", "requires_review"]
    explanation: str
    confidence: ConfidenceLevel
    source_ids: list[str] = Field(default_factory=list)
    missing_dependencies: list[str] = Field(default_factory=list)


class DevelopmentCalculations(BaseModel):
    model_config = ConfigDict(extra="forbid")

    maximum_footprint: DevelopmentCalculation
    gross_envelope: DevelopmentCalculation
    estimated_unit_capacity: DevelopmentCalculation

    def __getitem__(self, key: str) -> DevelopmentCalculation:
        return getattr(self, key)

    def items(self):
        return self.model_dump().items()


class EnvelopeControlMode(str, Enum):
    PERCENTAGE_COVERAGE = "percentage_coverage"
    GEOMETRY_AND_SETBACKS = "geometry_and_setbacks"
    NON_NUMERIC_REGULATORY_ENVELOPE = "non_numeric_regulatory_envelope"
    UNRESOLVED = "unresolved"


class CanonicalDevelopmentStandards(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_stories: int | None = None
    max_height_ft: float | None = None
    min_stories: int | None = None
    min_height_ft: float | None = None
    selected_height_tier: dict[str, Any] | None = None
    lot_coverage_pct: float | None = None
    coverage_control_method: Literal[
        "percentage",
        "setback_and_stepback",
        "building_depth",
        "not_separately_regulated",
        "unresolved",
    ] = "unresolved"


class ConfidenceDimensionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: ConfidenceLevel
    reasons: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)


class OverallConfidenceAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overall_confidence: ConfidenceLevel
    status: Literal[
        "answered", "conditionally_answered", "partially_answered", "blocked"
    ]
    source_authority: ConfidenceDimensionResult
    source_currency: ConfidenceDimensionResult
    applicability: ConfidenceDimensionResult
    extraction_validation: ConfidenceDimensionResult
    parcel_facts: ConfidenceDimensionResult
    spatial_resolution: ConfidenceDimensionResult
    calculation_reproducibility: ConfidenceDimensionResult
    citation_completeness: ConfidenceDimensionResult
    public_reasons: list[str] = Field(default_factory=list)


class GeospatialVerificationSummary(BaseModel):
    """Public-safe summary; raw control points and geometries are never exposed."""

    model_config = ConfigDict(extra="forbid")
    status: Literal["verified", "conditional", "review_required", "unresolved"]
    frontage_names: list[str] = Field(default_factory=list)
    lot_classification: str = "unresolved"
    map3_status: str = "not_applicable"
    map5_status: str = "not_applicable"
    curb_row_status: str = "not_available"
    setback_explanations: list[str] = Field(default_factory=list)
    story_band_envelope_status: str = "not_calculable"
    unresolved_dependencies: list[str] = Field(default_factory=list)
    supporting_source_ids: list[str] = Field(default_factory=list)


class DeepFeasibilityRuntimeStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    environmental_status: str = "Not Queried"
    precedent_status: str = "Not Queried"
    approval_status: str = "Not Queried"
    financial_status: str = "Financial assumptions not yet provided."
    sources_configured: list[str] = Field(default_factory=list)
    sources_queried: list[str] = Field(default_factory=list)
    sources_succeeded: list[str] = Field(default_factory=list)
    sources_failed: list[str] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    configuration_issues: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class DevelopmentAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analysis_title: str = "Preliminary Development Analysis"
    analysis_status: Literal["complete", "partial", "blocked"]
    property_summary: PropertySummary
    applicable_zoning: ApplicableZoningSummary
    land_use_area_resolution: Literal[
        "resolved", "multiple_candidates", "unresolved"
    ] = "unresolved"
    selected_land_use_area: str | None = None
    land_use_areas_found: list[LandUseAreaSummary] = Field(default_factory=list)
    potential_development: list[DevelopmentFinding]
    development_standards: list[DevelopmentFinding]
    canonical_standards: CanonicalDevelopmentStandards = Field(
        default_factory=CanonicalDevelopmentStandards
    )
    envelope_control_mode: EnvelopeControlMode = EnvelopeControlMode.UNRESOLVED
    calculations: DevelopmentCalculations
    risks: list[str]
    development_risks: list[DevelopmentRisk] = Field(default_factory=list)
    technical_audit: list[DevelopmentRisk] = Field(default_factory=list)
    missing_information: list[str]
    sources: list[DevelopmentSource]
    overall_confidence: ConfidenceLevel
    confidence_assessment: OverallConfidenceAssessment | None = None
    disclaimer: str
    geospatial_verification: "GeospatialVerificationSummary | None" = None
    scenario_inputs: DevelopmentScenarioInputs | None = None
    development_scenario: DevelopmentScenarioResult | None = None
    development_options: DevelopmentOptionsResult | None = None
    regulatory_input_consistency_status: Literal["consistent", "inconsistent"] | None = None
    regulatory_fields_propagated: list[str] = Field(default_factory=list)
    regulatory_fields_missing_after_propagation: list[str] = Field(default_factory=list)
    environmental_constraints: EnvironmentalConstraintResult | None = None
    planning_precedents: list[PrecedentMatch] = Field(default_factory=list)
    precedent_summary: PrecedentPatternSummary | None = None
    precedent_risk: str | None = None
    utility_review: UtilityReviewResult | None = None
    building_code_screening: BuildingCodeScreeningResult | None = None
    agency_review_requirements: list[AgencyReviewRequirement] = Field(default_factory=list)
    approval_path: ApprovalPathResult | None = None
    required_professionals: list[str] = Field(default_factory=list)
    missing_project_information: list[str] = Field(default_factory=list)
    financial_feasibility: FinancialFeasibilityResult | None = None
    financial_scenario_comparison: dict[str, Any] | None = None
    deep_feasibility_runtime_status: DeepFeasibilityRuntimeStatus = Field(
        default_factory=DeepFeasibilityRuntimeStatus
    )

    @model_validator(mode="before")
    @classmethod
    def reject_nested_internal_fields(cls, value: Any) -> Any:
        _reject_internal_keys(value)
        return value

    @model_validator(mode="after")
    def validate_public_source_graph(self) -> "DevelopmentAnalysis":
        source_ids = {item.source_id for item in self.sources if item.source_id}
        referenced: set[str] = set()
        for finding in [*self.potential_development, *self.development_standards]:
            referenced.update(finding.source_ids)
            if finding.status in {"permitted", "prohibited"} and not finding.source_ids:
                raise ValueError(
                    f"{finding.status} finding {finding.category!r} requires a source."
                )
        for area in self.land_use_areas_found:
            referenced.update(area.source_ids)
            for finding in [*area.permitted_uses, *area.standards]:
                referenced.update(finding.source_ids)
            if isinstance(finding.value, (int, float)) and not isinstance(
                finding.value, bool
            ) and not finding.source_ids:
                raise ValueError(
                    f"Numerical finding {finding.category!r} requires a source."
                )
        for calculation in (
            self.calculations.maximum_footprint,
            self.calculations.gross_envelope,
            self.calculations.estimated_unit_capacity,
        ):
            referenced.update(calculation.source_ids)
            if calculation.status == "calculated" and not calculation.source_ids:
                raise ValueError(
                    f"Calculated result {calculation.name!r} requires sources."
                )
        missing = referenced - source_ids
        if missing:
            raise ValueError(f"Unknown source IDs referenced by analysis: {sorted(missing)}.")
        unused = source_ids - referenced
        if unused:
            raise ValueError(f"Unused sources are forbidden: {sorted(unused)}.")
        return self


class DevelopmentAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address: str = Field(min_length=1)
