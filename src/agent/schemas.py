from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.schemas.evidence_package import EvidencePackage
from src.schemas.property import PropertyRecord, ZoningRecord
from src.schemas.structured_zoning_answer import ZoningTopic
from src.schemas.unit_capacity import UnitCapacityAssumptions, UnitCapacityCalculationResult
from src.schemas.zoning_calculation import StoryLimitDetermination, ZoningCalculationResult
from src.schemas.zoning_rules import ZoningRules
from src.schemas.regulatory_assertion import RegulatoryAssertion
from src.schemas.documents import ApplicableDocumentResolution


class AgentBaseModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_assignment=True,
        allow_inf_nan=False,
    )


class ToolName(str, Enum):
    RESOLVE_ADDRESS = "resolve_address"
    GET_PARCEL = "get_parcel"
    GET_ZONING = "get_zoning"
    GET_REGULATORY_DOCUMENTS = "get_regulatory_documents"
    EXTRACT_DEVELOPMENT_RULES = "extract_development_rules"
    CALCULATE_DEVELOPMENT_ENVELOPE = "calculate_development_envelope"
    CALCULATE_PRELIMINARY_UNIT_CAPACITY = "calculate_preliminary_unit_capacity"


class ToolExecutionStatus(str, Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


class AgentRunStatus(str, Enum):
    COMPLETED = "completed"
    COMPLETED_WITH_WARNINGS = "completed_with_warnings"
    PARTIAL = "partial"
    NEEDS_HUMAN_REVIEW = "needs_human_review"
    FAILED = "failed"


class FailureStage(str, Enum):
    ADDRESS = "address"
    PARCEL = "parcel"
    ZONING = "zoning"
    DOCUMENTS = "documents"
    RULE_EXTRACTION = "rule_extraction"
    RULE_VALIDATION = "rule_validation"
    ENVELOPE_CALCULATION = "envelope_calculation"
    UNIT_CAPACITY = "unit_capacity"
    REPORT_PAYLOAD = "report_payload"


class AddressResult(AgentBaseModel):
    normalized_address: str = Field(min_length=1)
    latitude: float
    longitude: float


class Coordinates(AgentBaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class RegulatoryDocumentReference(AgentBaseModel):
    document_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    document_type: str = Field(min_length=1)
    applicability_reason: str = Field(min_length=1)
    registry_source: str | None = None
    local_artifact_path: str | None = None
    source_role: str
    status: str | None = None
    legal_status: str | None = None
    applicable_sections: list[str] = Field(default_factory=list)
    apply_separately: bool | None = None
    incorporated_into_primary: bool | None = None
    priority: int | None = Field(default=None, ge=1)
    text_retrieval_available: bool = False
    amends_document_id: str | None = None
    amendment_relationship_status: str | None = None
    affected_sections: list[str] = Field(default_factory=list)
    affected_zones: list[str] = Field(default_factory=list)
    currency: dict[str, Any] = Field(default_factory=dict)
    classification: dict[str, Any] = Field(default_factory=dict)


class GetRegulatoryDocumentsToolOutput(AgentBaseModel):
    documents: list[RegulatoryDocumentReference]
    applicable_document_resolution: ApplicableDocumentResolution | None = None
    unresolved_document_requirements: list[str]
    warnings: list[str]


class ResolveAddressToolInput(AgentBaseModel):
    address: str = Field(min_length=1)


class ResolveAddressToolOutput(AgentBaseModel):
    address_result: AddressResult


class GetParcelToolInput(AgentBaseModel):
    coordinates: Coordinates
    normalized_address: str = Field(min_length=1)


class GetParcelToolOutput(AgentBaseModel):
    property_record: PropertyRecord


class GetZoningToolInput(AgentBaseModel):
    property_record: PropertyRecord


class GetZoningToolOutput(AgentBaseModel):
    zoning_context: ZoningRecord


class GetRegulatoryDocumentsToolInput(AgentBaseModel):
    property_record: PropertyRecord
    zoning_context: ZoningRecord


class ExtractDevelopmentRulesToolInput(AgentBaseModel):
    documents: GetRegulatoryDocumentsToolOutput
    property_record: PropertyRecord
    zoning_context: ZoningRecord
    requested_topics: list[ZoningTopic] | None = None


class ExtractDevelopmentRulesToolOutput(AgentBaseModel):
    evidence_package: EvidencePackage
    zoning_rules: ZoningRules


class CalculateDevelopmentEnvelopeToolInput(AgentBaseModel):
    property_record: PropertyRecord
    zoning_rules: ZoningRules
    story_limit_selection: StoryLimitDetermination


class CalculateDevelopmentEnvelopeToolOutput(AgentBaseModel):
    zoning_calculation: ZoningCalculationResult


class CalculateUnitCapacityToolInput(AgentBaseModel):
    zoning_calculation: ZoningCalculationResult
    assumptions: UnitCapacityAssumptions


class CalculateUnitCapacityToolOutput(AgentBaseModel):
    unit_capacity: UnitCapacityCalculationResult


class ToolExecutionRecord(AgentBaseModel):
    sequence: int = Field(gt=0)
    tool_name: ToolName
    status: ToolExecutionStatus
    started_at: datetime
    completed_at: datetime
    duration_ms: float = Field(ge=0)
    input_summary: dict[str, Any]
    output_summary: dict[str, Any] | None
    error_type: str | None
    error_message: str | None
    warnings: list[str]


class AgentRunRequest(AgentBaseModel):
    address: str = Field(min_length=1)
    requested_topics: list[ZoningTopic] | None = None
    unit_capacity_assumptions: UnitCapacityAssumptions | None = None
    include_preliminary_unit_capacity: bool = False

    @model_validator(mode="after")
    def validate_unit_capacity_request(self) -> AgentRunRequest:
        if self.include_preliminary_unit_capacity and self.unit_capacity_assumptions is None:
            raise ValueError("unit_capacity_assumptions are required when unit capacity is requested.")
        if not self.include_preliminary_unit_capacity and self.unit_capacity_assumptions is not None:
            raise ValueError("unit_capacity_assumptions require include_preliminary_unit_capacity=true.")
        return self


class ContextCompletenessResult(AgentBaseModel):
    can_resolve_documents: bool
    requires_human_review: bool
    missing_inputs: list[str]
    warnings: list[str]


class DocumentCoverageResult(AgentBaseModel):
    can_extract_rules: bool
    requires_human_review: bool
    missing_inputs: list[str]
    warnings: list[str]


class RuleCompletenessResult(AgentBaseModel):
    can_calculate_envelope: bool
    requires_human_review: bool
    missing_inputs: list[str]
    conflicts: list[str]
    warnings: list[str]


class EvidenceReference(AgentBaseModel):
    source_section_index: int = Field(ge=0)
    document_id: str
    chunk_id: str
    section_title: str | None
    page_number: int | None


class FeasibilityReportPayload(AgentBaseModel):
    property_summary: PropertyRecord
    zoning_summary: ZoningRecord
    regulatory_documents: list[RegulatoryDocumentReference]
    development_rules: ZoningRules | None
    # Candidate assertions remain available to internal legacy callers, but they
    # are never part of the user-facing report serialization boundary.
    regulatory_assertions: list[RegulatoryAssertion] = Field(
        default_factory=list, exclude=True, repr=False
    )
    zoning_calculation: ZoningCalculationResult | None
    unit_capacity: UnitCapacityCalculationResult | None
    evidence_references: list[EvidenceReference]
    planning_assumptions: UnitCapacityAssumptions | None
    uncertainties: list[str]
    warnings: list[str]
    human_review_items: list[str]
    legal_disclaimer: str


class FeasibilityAnalysisResult(AgentBaseModel):
    run_id: str
    status: AgentRunStatus
    request: AgentRunRequest
    address_result: AddressResult | None
    property_record: PropertyRecord | None
    zoning_context: ZoningRecord | None
    regulatory_documents: GetRegulatoryDocumentsToolOutput | None
    zoning_rules: ZoningRules | None
    regulatory_assertions: list[RegulatoryAssertion] = Field(default_factory=list)
    zoning_calculation: ZoningCalculationResult | None
    unit_capacity: UnitCapacityCalculationResult | None
    report_payload: FeasibilityReportPayload | None
    warnings: list[str]
    uncertainties: list[str]
    unresolved_inputs: list[str]
    failure_stage: FailureStage | None
    error_type: str | None
    error_message: str | None
    tool_trace: list[ToolExecutionRecord]
