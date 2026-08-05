from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class SourceStatus(str, Enum):
    DRAFT = "Draft"
    PROCESSING = "Processing"
    NEEDS_REVIEW = "Needs Review"
    READY_FOR_TESTING = "Ready for Testing"
    ACTIVE = "Active"
    SUPERSEDED = "Superseded"
    INACTIVE = "Inactive"
    FAILED = "Failed"


class ReviewStatus(str, Enum):
    PENDING = "pending"
    PASSED = "passed"
    FAILED = "failed"


class CheckStatus(str, Enum):
    NOT_RUN = "not_run"
    PASSED = "passed"
    WARNING = "warning"
    FAILED = "failed"


class RelationshipType(str, Enum):
    NEW = "New"
    AMENDMENT = "Amendment"
    REPLACEMENT = "Replacement"


class ManagedDocumentType(str, Enum):
    UNCLASSIFIED = "Unclassified"
    ZONING_ORDINANCE = "Zoning Ordinance"
    REDEVELOPMENT_PLAN = "Redevelopment Plan"
    OVERLAY_DOCUMENT = "Overlay Document"
    DESIGN_STANDARDS = "Design Standards"
    AMENDMENT = "Amendment"
    OFFICIAL_PLANNING_GUIDANCE = "Official Planning Guidance"
    PROCEDURAL_GUIDANCE = "Procedural Guidance"
    MAP = "Map"
    PLANNING_APPLICATION = "Planning Application"
    SUPPLEMENTAL_REFERENCE = "Supplemental Reference"
    OFFICIAL_MAP = "Official Map"
    HISTORIC_REGULATION = "Historic District Regulation"
    PLANNING_BOARD_RESOLUTION = "Planning Board Resolution"
    MUNICIPAL_CODE_WEBPAGE = "Municipal Code Webpage"
    OTHER = "Other Official Regulatory Document"


class CandidateRuleDecision(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CORRECTED = "corrected"
    EXCLUDED = "excluded"


class CandidateRule(BaseModel):
    model_config = ConfigDict(extra="allow")
    candidate_id: str
    rule_type: str
    extracted_value: Any = None
    unit: str | None = None
    conditions: list[str] = Field(default_factory=list)
    page: int | None = None
    section: str | None = None
    excerpt: str
    confidence: float = Field(default=0, ge=0, le=1)
    decision: CandidateRuleDecision = CandidateRuleDecision.PENDING
    original_value: Any = None
    corrected_value: Any = None
    corrected_by: str | None = None
    corrected_at: datetime | None = None
    correction_note: str | None = None
    exclusion_reason: str | None = None

    @model_validator(mode="after")
    def provenance_required(self):
        if self.decision in {CandidateRuleDecision.CONFIRMED, CandidateRuleDecision.CORRECTED}:
            if not self.page and not self.section:
                raise ValueError("Confirmed rules require a page or section citation.")
        return self


class ManagedRegulatorySource(BaseModel):
    model_config = ConfigDict(extra="allow")
    document_id: str = Field(pattern=r"^[a-z0-9_]+$")
    document_title: str | None = None
    document_type: ManagedDocumentType | None = None
    source_url: HttpUrl | None = None
    stored_file_path: str | None = None
    authority: str | None = None
    jurisdiction: str | None = None
    adoption_date: date | None = None
    effective_date: date | None = None
    effective_date_unverified: bool = False
    valid_through: date | None = None
    applicable_zones: list[str] = Field(default_factory=list)
    applicable_overlays: list[str] = Field(default_factory=list)
    applicable_redevelopment_areas: list[str] = Field(default_factory=list)
    applicable_parcels: list[str] = Field(default_factory=list)
    version: str | None = None
    relationship_type: RelationshipType = RelationshipType.NEW
    parent_document_id: str | None = None
    supersedes_document_id: str | None = None
    amends_document_id: str | None = None
    amended_sections: list[str] = Field(default_factory=list)
    amendment_effect: str | None = None
    uploaded_by: str
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    review_status: ReviewStatus = ReviewStatus.PENDING
    activation_status: SourceStatus = SourceStatus.DRAFT
    activated_at: datetime | None = None
    deactivated_at: datetime | None = None
    deactivation_reason: str | None = None
    file_hash: str | None = None
    content_hash: str | None = None
    page_count: int | None = None
    ocr_required: bool | None = None
    parser_version: str | None = None
    index_version: str | None = None
    extraction_status: CheckStatus = CheckStatus.NOT_RUN
    validation_status: CheckStatus = CheckStatus.NOT_RUN
    test_status: CheckStatus = CheckStatus.NOT_RUN
    golden_case_status: CheckStatus = CheckStatus.NOT_RUN
    test_index_status: CheckStatus = CheckStatus.NOT_RUN
    candidate_rules: list[CandidateRule] = Field(default_factory=list)
    processing_result: dict[str, Any] = Field(default_factory=dict)
    notes: str | None = None
    metadata_completeness_status: str = "Incomplete"
    missing_metadata_fields: list[str] = Field(default_factory=list)
    metadata_origin: str = "Not Available"
    uploader_session_id: str | None = None
    upload_id: str | None = None
    storage_mode: str = "local_staging"
    automated_test_status: CheckStatus = CheckStatus.NOT_RUN
    automated_test_result: dict[str, Any] = Field(default_factory=dict)
    activation_mode: str | None = None
    authority_level: str | None = None
    processing_error: dict[str, Any] | None = None
    activation_error: dict[str, Any] | None = None
    current_content_hash: str | None = None
    classification_status: str = "Pending Processing"
    processing_status: str = "not_started"
    runtime_availability_status: str = "Not Available"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_dates_and_relationship(self):
        if self.valid_through and self.effective_date and self.valid_through < self.effective_date:
            raise ValueError("Valid Through cannot be earlier than Effective Date.")
        if self.relationship_type is RelationshipType.REPLACEMENT and not self.supersedes_document_id:
            raise ValueError("Replacement sources require a replaced document.")
        if self.relationship_type is RelationshipType.AMENDMENT and not self.amends_document_id:
            raise ValueError("Amendments require an amended document.")
        return self

    @property
    def has_applicability(self) -> bool:
        return bool(self.applicable_zones or self.applicable_overlays or self.applicable_redevelopment_areas or self.applicable_parcels)


class AuditEvent(BaseModel):
    event_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    user: str
    role: str
    action: str
    document_id: str
    previous_state: str | None = None
    new_state: str | None = None
    changed_fields: list[str] = Field(default_factory=list)
    reason: str | None = None
    result: str
    related_index_version: str | None = None
    error_reference: str | None = None


class SourceManagerRole(str, Enum):
    VIEWER = "Viewer"
    PUBLIC_CONTRIBUTOR = "Public Contributor"
    SYSTEM_PROCESSOR = "System Processor"
    SOURCE_MANAGER = "Source Manager"
    SYSTEM_ADMINISTRATOR = "System Administrator"


class SourceOperationResult(BaseModel):
    operation_id: str = Field(default_factory=lambda: uuid4().hex)
    source_id: str | None = None
    operation: str
    status: str
    stage: str
    created: bool = False
    already_exists: bool = False
    updated: bool = False
    draft_status: str | None = None
    processing_status: str | None = None
    test_status: str | None = None
    activation_status: str | None = None
    runtime_status: str | None = None
    messages: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error_code: str | None = None
    error_reference: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class SourceValidationResult(BaseModel):
    source_id: str
    content_hash: str = ""
    status: str
    file_ready: bool
    parser_ready: bool
    metadata_status: str
    lineage_ready: bool
    security_ready: bool
    candidate_index_ready: bool
    checks: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    next_action: str | None = None
