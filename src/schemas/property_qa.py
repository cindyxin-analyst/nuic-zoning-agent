from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator
from src.schemas.in_memory_documents import DocumentAcquisitionRecord, DocumentAcquisitionMode
from src.schemas.rdp_rules import RdpDevelopmentRule
from src.schemas.property_rules import RuleFinding


class UnifiedAnswerStatus(str, Enum):
    ANSWERED = "answered"
    PARTIALLY_ANSWERED = "partially_answered"
    REQUIRES_PROJECT_DETAILS = "requires_project_details"
    UNRESOLVED = "unresolved"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    UNSUPPORTED_QUESTION = "unsupported_question"
    PROPERTY_RESOLUTION_FAILED = "property_resolution_failed"


class PropertyQuestionResolutionMode(str, Enum):
    PROVIDED_CONTEXT = "provided_context"
    TEST_FIXTURE = "test_fixture"


class UnifiedPropertyQuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address: str | None = None
    property_context_id: str | None = None
    question: str = Field(min_length=1, max_length=1000)
    conversation_id: str | None = None
    resolution_mode: PropertyQuestionResolutionMode = PropertyQuestionResolutionMode.PROVIDED_CONTEXT
    acquisition_mode: DocumentAcquisitionMode = DocumentAcquisitionMode.AUTO

    @model_validator(mode="after")
    def validate_identifier(self) -> "UnifiedPropertyQuestionRequest":
        if not self.address and not self.property_context_id:
            raise ValueError("address or property_context_id is required.")
        if not self.question.strip():
            raise ValueError("question cannot be blank.")
        return self


class PropertyContextSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_zoning: dict[str, Any] | None = None
    redevelopment_plan: dict[str, Any] | None = None
    overlay: list[str] = Field(default_factory=list)
    historic_district: str | None = None


class UnifiedSupportingSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    citation_number: int = Field(ge=1)
    document_id: str
    document_title: str
    document_type: str
    source_role_label: str | None = None
    section_id: str | None = None
    section_label: str | None = None
    section_title: str | None = None
    page_number: int | None = None
    file_page_index: int | None = None
    source_anchor: str | None = None
    display_locator: str
    official_source_url: str | None = Field(default=None, exclude=True)
    source_url: str | None = Field(default=None, exclude=True)
    source_indexes: list[str] = Field(default_factory=list)


class AnswerClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str
    topic: str
    text: str
    citation_numbers: list[int] = Field(default_factory=list)
    source_indexes: list[str] = Field(default_factory=list)
    status: str = "supported"
    validation_status: str = "source_verified"
    claim_generation_method: str = "structured_rule"
    document_id: str | None = None
    internal_zone: str | None = None

class RelevantSourceExcerpt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    citation_number: int = Field(ge=1)
    document_title: str
    section_title: str | None = None
    page_number: int | None = None
    page_label: str | None = None
    excerpt: str = Field(min_length=1, max_length=700)
    source_index: str


class ExcludedDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    title: str
    reason: str
    user_facing_note: str


class UnifiedTopicResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic: str
    answer_status: str
    answer: str
    document_ids: list[str] = Field(default_factory=list)
    section_ids: list[str] = Field(default_factory=list)
    source_indexes: list[int] = Field(default_factory=list)
    important_notes: list[str] = Field(default_factory=list)
    valid_as_of: str | None = None
    audit_as_of: str | None = None


class UnifiedAuditMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    property_context_id: str
    verified_at: str | None = None
    valid_as_of: str | None = None
    audit_as_of: str | None = None
    applicable_document_ids: list[str] = Field(default_factory=list)
    evidence_document_ids: list[str] = Field(default_factory=list)
    excluded_document_ids: list[str] = Field(default_factory=list)
    retrieval_topic_count: int = 0
    evidence_count: int = 0
    blocking_diagnostics: list[str] = Field(default_factory=list)
    document_acquisitions: list[DocumentAcquisitionRecord] = Field(default_factory=list)
    claim_diagnostics: dict[str, Any] = Field(default_factory=dict)


class UnifiedPropertyQuestionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address: str
    normalized_address: str
    property_context_summary: PropertyContextSummary
    question: str
    answer: str
    answer_status: UnifiedAnswerStatus
    answer_claims: list[AnswerClaim] = Field(default_factory=list)
    supporting_sources: list[UnifiedSupportingSource] = Field(default_factory=list)
    relevant_excerpts: list[RelevantSourceExcerpt] = Field(default_factory=list)
    rdp_development_rules: list[RdpDevelopmentRule] = Field(default_factory=list)
    zone_rule_findings: list[RuleFinding] = Field(default_factory=list)
    important_notes: list[str] = Field(default_factory=list)
    topic_results: list[UnifiedTopicResult] = Field(default_factory=list)
    applicable_documents: list[dict[str, Any]] = Field(default_factory=list)
    evidence_document_ids: list[str] = Field(default_factory=list)
    excluded_documents: list[ExcludedDocument] = Field(default_factory=list)
    audit_metadata: UnifiedAuditMetadata
