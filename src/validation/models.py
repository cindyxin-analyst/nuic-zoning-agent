from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.agent.schemas import FeasibilityAnalysisResult
from src.schemas.property import PropertyRecord, ZoningRecord
from src.schemas.unit_capacity import UnitCapacityCalculationResult
from src.schemas.zoning_calculation import ZoningCalculationResult
from src.schemas.regulatory_assertion import ListSemantics, RegulatoryAssertion


class ValidationSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class ValidationStatus(str, Enum):
    PASSED = "passed"
    PASSED_WITH_WARNINGS = "passed_with_warnings"
    FAILED = "failed"


class ValidationCode(str, Enum):
    PARCEL_NOT_FOUND = "PARCEL_NOT_FOUND"
    LOT_AREA_MISSING = "LOT_AREA_MISSING"
    LOT_AREA_INVALID = "LOT_AREA_INVALID"
    LOT_AREA_SOURCE_MISSING = "LOT_AREA_SOURCE_MISSING"
    ZONING_NOT_IDENTIFIED = "ZONING_NOT_IDENTIFIED"
    PRIMARY_DOCUMENT_MISSING = "PRIMARY_DOCUMENT_MISSING"
    DOCUMENT_EFFECTIVE_DATE_MISSING = "DOCUMENT_EFFECTIVE_DATE_MISSING"
    MAX_STORIES_MISSING = "MAX_STORIES_MISSING"
    MAX_STORIES_EVIDENCE_MISSING = "MAX_STORIES_EVIDENCE_MISSING"
    MAX_STORIES_CONFLICT = "MAX_STORIES_CONFLICT"
    COVERAGE_MISSING = "COVERAGE_MISSING"
    COVERAGE_EVIDENCE_MISSING = "COVERAGE_EVIDENCE_MISSING"
    COVERAGE_CONFLICT = "COVERAGE_CONFLICT"
    CALCULATION_INPUT_MISSING = "CALCULATION_INPUT_MISSING"
    CALCULATION_FORMULA_MISSING = "CALCULATION_FORMULA_MISSING"
    CALCULATION_OUTPUT_MISMATCH = "CALCULATION_OUTPUT_MISMATCH"
    CALCULATION_NOT_REPRODUCIBLE = "CALCULATION_NOT_REPRODUCIBLE"
    SOURCE_CONFLICT = "SOURCE_CONFLICT"
    CRITICAL_RULE_MISSING = "CRITICAL_RULE_MISSING"
    EVIDENCE_REFERENCE_INVALID = "EVIDENCE_REFERENCE_INVALID"
    NORMALIZATION_FAILED = "NORMALIZATION_FAILED"
    DERIVED_VALUE_DEPENDS_ON_UNVERIFIED_INPUT = "DERIVED_VALUE_DEPENDS_ON_UNVERIFIED_INPUT"
    DERIVED_VALUE_DEPENDS_ON_CONFLICTING_INPUT = "DERIVED_VALUE_DEPENDS_ON_CONFLICTING_INPUT"
    DERIVED_FIELD_DEPENDENCY_CYCLE = "DERIVED_FIELD_DEPENDENCY_CYCLE"
    EVIDENCE_TARGET_MISSING = "EVIDENCE_TARGET_MISSING"
    EVIDENCE_TARGET_MISMATCH = "EVIDENCE_TARGET_MISMATCH"
    EVIDENCE_DOCUMENT_UNKNOWN = "EVIDENCE_DOCUMENT_UNKNOWN"
    EVIDENCE_DOCUMENT_UNOFFICIAL = "EVIDENCE_DOCUMENT_UNOFFICIAL"
    EVIDENCE_DOCUMENT_SUPERSEDED = "EVIDENCE_DOCUMENT_SUPERSEDED"
    EVIDENCE_LOCATOR_MISSING = "EVIDENCE_LOCATOR_MISSING"
    SOURCE_ASSERTIONS_INCOMPLETE = "SOURCE_ASSERTIONS_INCOMPLETE"


class ValidationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ValidationCode
    severity: ValidationSeverity
    field_name: str | None = None
    message: str
    remediation: str | None = None
    source_document_ids: list[str] = Field(default_factory=list)
    source_section_ids: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ValidationCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    passed: bool
    blocking: bool
    issues: list[ValidationIssue] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ValidationStatus
    report_generation_allowed: bool
    checks: list[ValidationCheck] = Field(default_factory=list)
    issues: list[ValidationIssue] = Field(default_factory=list)
    blocking_issue_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    verified_fields: list[str] = Field(default_factory=list)
    unverified_fields: list[str] = Field(default_factory=list)
    missing_critical_fields: list[str] = Field(default_factory=list)
    conflict_fields: list[str] = Field(default_factory=list)
    verified_assertions: list["ValidatedRegulatoryAssertion"] = Field(default_factory=list)
    verified_assertion_ids: list[str] = Field(default_factory=list)
    assertion_coverage_by_field: dict[str, str] = Field(default_factory=dict)
    controlling_rule_fields: dict[str, list[str]] = Field(default_factory=dict)
    validation_version: str = "phase11-v1"


class RegulatoryDocumentContext(BaseModel):
    model_config = ConfigDict(extra="allow")

    document_id: str
    title: str
    document_type: str | None = None
    source_role: str | None = None
    official: bool = True
    registry_source: str | None = None
    document_url: str | None = None
    local_artifact_path: str | None = None
    effective_date: str | None = None
    adoption_date: str | None = None
    ordinance_adoption_date: str | None = None
    amendment_effective_date: str | None = None
    version_date: str | None = None
    current_as_of_date: str | None = None
    version_label: str | None = None
    status: str | None = None
    legal_status: str | None = None
    supersedes: list[str] = Field(default_factory=list)
    superseded_by: list[str] = Field(default_factory=list)
    currency: dict[str, Any] | None = None
    section_currency: dict[str, dict[str, Any]] = Field(default_factory=dict)


class ValidatedRegulatoryAssertion(BaseModel):
    """A minimal assertion whose provenance and value were verified by Phase 11."""

    model_config = ConfigDict(extra="forbid")

    assertion_id: str
    field_name: str
    canonical_value: Any
    list_semantics: ListSemantics = ListSemantics.UNKNOWN
    source_document_id: str
    source_section_id: str | None = None
    page_number: int | None = None
    regulatory_scope: str | None = None
    standard_kind: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ValidationContext(BaseModel):
    """Nullable adapter over the existing Phase 10 result and legacy payloads."""

    model_config = ConfigDict(arbitrary_types_allowed=True, extra="forbid")

    property_record: PropertyRecord | Any | None = None
    zoning_record: ZoningRecord | Any | None = None
    zoning_rules: Any | None = None
    regulatory_documents: list[RegulatoryDocumentContext] = Field(default_factory=list)
    calculation_result: ZoningCalculationResult | Any | None = None
    unit_estimate: UnitCapacityCalculationResult | Any | None = None
    regulatory_assertions: list[RegulatoryAssertion] = Field(default_factory=list)


class ReportMode(str, Enum):
    FACTUAL = "factual"
    VALIDATION_ONLY = "validation_only"


class ValidatedReportPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_generation_allowed: bool
    report_mode: ReportMode
    verified_facts: dict[str, Any] = Field(default_factory=dict)
    unverified_fields: list[str] = Field(default_factory=list)
    conflict_fields: list[str] = Field(default_factory=list)
    fallback_messages: dict[str, str] = Field(default_factory=dict)
    validation_issues: list[ValidationIssue] = Field(default_factory=list)
    validation_version: str = "phase11-v1"


AnalysisInput = ValidationContext | FeasibilityAnalysisResult | Any

ValidationResult.model_rebuild()
