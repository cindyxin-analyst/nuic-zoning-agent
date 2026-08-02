from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class OrdinanceImpactStatus(str, Enum):
    NO_CHAPTER_345_IMPACT = "no_chapter_345_impact"
    CHAPTER_345_GENERAL_IMPACT = "chapter_345_general_impact"
    SPECIFIC_SECTION_IMPACT = "specific_section_impact"
    MAP_ONLY_IMPACT = "map_only_impact"
    REDEVELOPMENT_PLAN_ONLY = "redevelopment_plan_only"
    AMBIGUOUS_IMPACT = "ambiguous_impact"
    TEXT_UNAVAILABLE = "text_unavailable"


class ReconciliationStatus(str, Enum):
    COMPLETE = "complete"
    UNRESOLVED = "unresolved"
    NOT_RELEVANT = "not_relevant"


class UnresolvedOrdinanceReason(str, Enum):
    TEXT_UNAVAILABLE = "text_unavailable"
    ATTACHMENT_UNAVAILABLE = "attachment_unavailable"
    AMBIGUOUS_SECTION_REFERENCE = "ambiguous_section_reference"
    AMBIGUOUS_CHAPTER_REFERENCE = "ambiguous_chapter_reference"
    MAP_DOCUMENT_NOT_PARSED = "map_document_not_parsed"
    MAP_ONLY_IMPACT_UNRESOLVED = "map_only_impact_unresolved"
    LEGAL_STATUS_UNCLEAR = "legal_status_unclear"
    EFFECTIVE_DATE_UNKNOWN = "effective_date_unknown"
    ORDINANCE_IDENTITY_UNCLEAR = "ordinance_identity_unclear"
    PARSER_FAILED = "parser_failed"
    UNSUPPORTED_DOCUMENT_FORMAT = "unsupported_document_format"
    OFFICIAL_SOURCE_CONFLICT = "official_source_conflict"
    DEFINITION_DEPENDENCY_UNRESOLVED = "definition_dependency_unresolved"
    MANUAL_LEGAL_REVIEW_REQUIRED = "manual_legal_review_required"


class DefinitionDependencyResult(str, Enum):
    DIRECT_DEPENDENCY = "direct_dependency"
    INDIRECT_DEPENDENCY = "indirect_dependency"
    NO_DEPENDENCY = "no_dependency"
    DEPENDENCY_UNKNOWN = "dependency_unknown"


class DefinitionDependencyAnalysisStatus(str, Enum):
    RESOLVED = "resolved"
    UNRESOLVED = "unresolved"
    NOT_APPLICABLE = "not_applicable"


class DefinitionTermOperation(str, Enum):
    ADD = "add"
    MODIFY = "modify"
    REPLACE = "replace"
    DELETE = "delete"
    RENAME = "rename"


class DefinitionTermImpact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical_term: str
    source_term: str
    source_locator: str
    operation: DefinitionTermOperation


class OrdinanceCodeImpact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    impact_status: OrdinanceImpactStatus
    affected_chapters: list[str] = Field(default_factory=list)
    affected_sections: list[str] = Field(default_factory=list)
    affected_section_ids: list[str] = Field(default_factory=list)
    affected_definition_terms: list[DefinitionTermImpact] = Field(default_factory=list)
    added_definition_terms: list[DefinitionTermImpact] = Field(default_factory=list)
    modified_definition_terms: list[DefinitionTermImpact] = Field(default_factory=list)
    deleted_definition_terms: list[DefinitionTermImpact] = Field(default_factory=list)
    affected_assertion_types: list[str] = Field(default_factory=list)
    dependency_analysis_status: DefinitionDependencyAnalysisStatus = DefinitionDependencyAnalysisStatus.NOT_APPLICABLE
    affects_r1: bool = False
    affects_r3: bool = False
    affected_question_categories: list[str] = Field(default_factory=list)
    unresolved_reasons: list[UnresolvedOrdinanceReason] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    diagnostic: str | None = None


class UncodifiedOrdinanceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ordinance_id: str
    ordinance_number: str
    official_title: str | None = None
    adopted_date: str | None = None
    effective_date: str | None = None
    source_url: str | None = None
    source_locator: str
    source_authority: str
    retrieved_at: str
    content_hash: str
    affected_chapters: list[str] = Field(default_factory=list)
    affected_sections: list[str] = Field(default_factory=list)
    text_retrieval_available: bool
    reconciliation_status: ReconciliationStatus
    impact: OrdinanceCodeImpact
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class UncodifiedOrdinanceInventory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "phase13d-1"
    source: str
    source_authority: str
    product_id: int
    source_snapshot_id: str
    inventory_retrieved_at: str
    inventory_content_hash: str
    codified_snapshot_id: str
    codified_through: str | None = None
    ordinances: list[UncodifiedOrdinanceRecord] = Field(default_factory=list)


class UnresolvedOrdinanceDiagnostic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ordinance_id: str
    ordinance_number: str
    unresolved_reasons: list[UnresolvedOrdinanceReason]
    affected_scope: list[str] = Field(default_factory=list)
    blocks_r1: bool = False
    blocks_r3: bool = False
    blocks_assertion_types: list[str] = Field(default_factory=list)
    diagnostic: str | None = None


class UncodifiedInventorySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_uncodified_ordinances: int
    total_resolved_ordinances: int
    total_unresolved_ordinances: int
    chapter_345_candidates: int
    resolved_chapter_345_ordinances: int
    unresolved_chapter_345_ordinances: int
    r1_relevant_ordinances: int
    r1_unresolved_ordinances: int
    r3_relevant_ordinances: int
    r3_unresolved_ordinances: int
    unresolved_ordinances: int = Field(
        description="Deprecated alias for total_unresolved_ordinances."
    )
    unresolved_diagnostics: list[UnresolvedOrdinanceDiagnostic] = Field(default_factory=list)


class DependencyResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ordinance_id: str
    ordinance_number: str
    assertion_type: str
    result: DefinitionDependencyResult
    affected_definition_terms: list[str] = Field(default_factory=list)
    assertion_definition_dependencies: list[str] = Field(default_factory=list)
    diagnostic: str | None = None


class ReconciliationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    zone: str | None = None
    section_id: str | None = None
    assertion_type: str | None = None
    question_category: str | None = None
    codified_through: str | None = None
    audit_as_of: str
    reconciliation_checked_at: str
    inventory_retrieved_at: str
    inventory_valid_as_of: str | None = None
    valid_as_of: str | None = None
    source_snapshot_id: str
    considered_uncodified_ordinance_ids: list[str] = Field(default_factory=list)
    relevant_uncodified_ordinance_ids: list[str] = Field(default_factory=list)
    irrelevant_uncodified_ordinance_ids: list[str] = Field(default_factory=list)
    unresolved_uncodified_ordinance_ids: list[str] = Field(default_factory=list)
    blocking_uncodified_ordinance_ids: list[str] = Field(default_factory=list)
    nonblocking_uncodified_ordinance_ids: list[str] = Field(default_factory=list)
    dependency_results: list[DependencyResult] = Field(default_factory=list)
    unresolved_diagnostics: list[UnresolvedOrdinanceDiagnostic] = Field(default_factory=list)
    reconciliation_complete: bool
    diagnostic: str | None = None

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_unresolved_valid_as_of(cls, data):
        if isinstance(data, dict) and data.get("reconciliation_complete") is False and data.get("valid_as_of"):
            migrated = dict(data)
            migrated.setdefault("audit_as_of", migrated["valid_as_of"])
            migrated.setdefault("reconciliation_checked_at", migrated["audit_as_of"])
            migrated.setdefault("inventory_retrieved_at", migrated["audit_as_of"])
            migrated["valid_as_of"] = None
            diagnostics = list(migrated.get("unresolved_diagnostics") or [])
            diagnostics.append({
                "ordinance_id": "legacy_payload",
                "ordinance_number": "legacy_payload",
                "unresolved_reasons": ["manual_legal_review_required"],
                "affected_scope": [],
                "diagnostic": "legacy_unresolved_valid_as_of_migrated",
            })
            migrated["unresolved_diagnostics"] = diagnostics
            return migrated
        if isinstance(data, dict):
            migrated = dict(data)
            if "inventory_valid_as_of" in migrated and "audit_as_of" not in migrated:
                migrated["audit_as_of"] = migrated["inventory_valid_as_of"]
            if "audit_as_of" in migrated:
                migrated.setdefault("reconciliation_checked_at", migrated["audit_as_of"])
                migrated.setdefault("inventory_retrieved_at", migrated["audit_as_of"])
            return migrated
        return data

    @model_validator(mode="after")
    def validate_time_semantics(self):
        if not self.reconciliation_complete and self.valid_as_of is not None:
            raise ValueError("valid_as_of cannot be set when reconciliation is incomplete")
        if self.reconciliation_complete and self.valid_as_of is None:
            raise ValueError("valid_as_of is required when reconciliation is complete")
        return self
