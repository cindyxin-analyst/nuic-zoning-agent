from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any
import json
import re

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.evidence_retrieval import ResolutionStatus, Topic


class SourceCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    document_id: str
    document_title: str
    source_type: str
    section_path: list[str] = Field(default_factory=list)
    section_identifier: str | None = None
    page_index: int | None = None
    pdf_page_number: int | None = None
    table_title: str | None = None
    excerpt: str


class RuleFinding(BaseModel):
    """Internal v1 finding; accepted findings adapt into existing public schemas."""

    model_config = ConfigDict(extra="forbid")
    schema_version: str = "rule-finding-v1"
    topic: Topic
    status: ResolutionStatus
    value: Any | None = None
    normalized_value: Any | None = None
    unit: str | None = None
    conditions: list[str] = Field(default_factory=list)
    exceptions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    applicable_zone: str
    controlling_document_id: str
    citations: list[SourceCitation] = Field(default_factory=list)
    extraction_method: str
    confidence: float = Field(ge=0, le=1)
    ocr_confidence: float | None = Field(default=None, ge=0, le=1)
    table_row: int | None = None
    table_column: int | None = None
    authority_rank: int | None = Field(default=None, ge=1)
    authority_type: str | None = None
    adoption_status: str | None = None
    effective_date: str | None = None
    adoption_identifier: str | None = None
    supersedes: list[str] = Field(default_factory=list)
    superseded_by: str | None = None
    applicability_basis: str | None = None
    currency_verified: bool | None = None
    currency_verified_at: str | None = None
    human_review_required: bool = False


class FindingValidationContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    controlling_document_ids: list[str]
    current_document_ids: list[str]
    applicable_zone: str
    parcel_facts: dict[str, Any] = Field(default_factory=dict)
    verified_dependencies: list[str] = Field(default_factory=list)
    expected_conditions: dict[str, list[str]] = Field(default_factory=dict)
    superseded_document_ids: list[str] = Field(default_factory=list)


class FindingValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accepted: bool
    finding: RuleFinding
    reasons: list[str] = Field(default_factory=list)


def validate_rule_finding(
    finding: RuleFinding,
    context: FindingValidationContext | dict[str, Any],
) -> FindingValidationResult:
    context = (
        context if isinstance(context, FindingValidationContext)
        else FindingValidationContext.model_validate(context)
    )
    reasons: list[str] = []
    if finding.controlling_document_id not in context.controlling_document_ids:
        reasons.append("wrong_controlling_document")
    if finding.controlling_document_id not in context.current_document_ids:
        reasons.append("document_not_current_or_adopted")
    if finding.controlling_document_id in context.superseded_document_ids:
        reasons.append("superseded_document")
    if _zone_key(finding.applicable_zone) != _zone_key(context.applicable_zone):
        reasons.append("wrong_zone")
    if finding.status in {ResolutionStatus.VERIFIED, ResolutionStatus.CONDITIONAL}:
        if not finding.citations:
            reasons.append("citation_required")
        elif any(not citation.excerpt.strip() for citation in finding.citations):
            reasons.append("source_excerpt_required")
    expected = context.expected_conditions.get(finding.topic.value, [])
    if expected and not all(_contains_condition(finding.conditions, item) for item in expected):
        reasons.append("condition_not_preserved")
    if finding.value is not None and finding.citations:
        rendered = str(finding.value)
        if isinstance(finding.value, (int, float)) and not any(
            rendered.rstrip("0").rstrip(".") in citation.excerpt
            for citation in finding.citations
        ):
            reasons.append("numeric_value_not_in_excerpt")
    if finding.extraction_method.startswith("ocr") and (
        finding.ocr_confidence is None or finding.ocr_confidence < 0.92
    ) and _critical_numeric(finding):
        reasons.append("low_ocr_confidence")
    if finding.status in {ResolutionStatus.VERIFIED, ResolutionStatus.CONDITIONAL} and finding.table_row is not None and (
        finding.table_column is None
        or not any(citation.table_title for citation in finding.citations)
    ):
        reasons.append("table_mapping_incomplete")
    missing_dependencies = [
        item for item in finding.dependencies
        if item not in context.verified_dependencies and item not in context.parcel_facts
    ]
    if missing_dependencies and finding.status is ResolutionStatus.VERIFIED:
        reasons.append("unverified_dependencies")
    bonus = finding.topic in {
        Topic.BONUS_RULES, Topic.TRANSIT_BONUS, Topic.CORNER_BONUS, Topic.OFFICE_BONUS,
    }
    if bonus and missing_dependencies and finding.status is not ResolutionStatus.CONDITIONAL:
        reasons.append("bonus_requires_conditional_status")
    return FindingValidationResult(accepted=not reasons, finding=finding, reasons=reasons)


def _critical_numeric(finding: RuleFinding) -> bool:
    return isinstance(finding.value, (int, float)) or bool(
        re.search(r"\d", str(finding.value or ""))
    )


def _contains_condition(conditions: list[str], expected: str) -> bool:
    needle = " ".join(expected.casefold().split())
    return any(needle in " ".join(item.casefold().split()) for item in conditions)


def _zone_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())


class CorrectionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    question: str
    property_id: str | None = None
    incorrect_answer: str
    incorrect_evidence: list[Any] = Field(default_factory=list)
    corrected_answer: str
    corrected_evidence: list[Any] = Field(default_factory=list)
    root_cause: str
    correction_type: str
    reviewer: str | None = None
    approved: bool = False
    regression_test_id: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def approved_requires_auditable_gate(self) -> "CorrectionRecord":
        if self.approved and (not self.reviewer or not self.regression_test_id):
            raise ValueError("Approved corrections require reviewer and regression_test_id.")
        return self


class CorrectionStore:
    """Append-only review store; only approved, tested records are production-readable."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def append(self, record: CorrectionRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(record.model_dump_json() + "\n")

    def history(self) -> list[CorrectionRecord]:
        if not self.path.exists():
            return []
        return [
            CorrectionRecord.model_validate(json.loads(line))
            for line in self.path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def production_corrections(self) -> list[CorrectionRecord]:
        return [
            item for item in self.history()
            if item.approved and item.reviewer and item.regression_test_id
        ]


class CorrectionStatus(str, Enum):
    SUBMITTED = "submitted"
    TRIAGED = "triaged"
    EVIDENCE_CHECKED = "evidence_checked"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"
    ROLLED_BACK = "rolled_back"


class CorrectionApprovalRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    correction_id: str
    status: CorrectionStatus = CorrectionStatus.SUBMITTED
    submitted_by: str
    document_id: str
    finding_id: str
    source_page: int | None = None
    source_section: str | None = None
    source_table: str | None = None
    zone_id: str | None = None
    subdistrict_id: str | None = None
    proposed_change: dict[str, Any]
    before_value: Any = None
    official_source_verified: bool = False
    adoption_currentness_verified: bool = False
    reviewed_by: str | None = None
    correction_reason: str
    affected_finding_ids: list[str] = Field(default_factory=list)
    affected_golden_cases: list[str] = Field(default_factory=list)
    golden_cases_rerun: bool = False
    approved_at: datetime | None = None
    published_at: datetime | None = None
    rollback_reference: str | None = None


ALLOWED_CORRECTION_TRANSITIONS = {
    CorrectionStatus.SUBMITTED: {CorrectionStatus.TRIAGED, CorrectionStatus.REJECTED},
    CorrectionStatus.TRIAGED: {CorrectionStatus.EVIDENCE_CHECKED, CorrectionStatus.REJECTED},
    CorrectionStatus.EVIDENCE_CHECKED: {CorrectionStatus.APPROVED, CorrectionStatus.REJECTED},
    CorrectionStatus.APPROVED: {CorrectionStatus.PUBLISHED, CorrectionStatus.REJECTED},
    CorrectionStatus.PUBLISHED: {CorrectionStatus.ROLLED_BACK},
    CorrectionStatus.REJECTED: set(),
    CorrectionStatus.ROLLED_BACK: set(),
}


def transition_correction(
    record: CorrectionApprovalRecord,
    target: CorrectionStatus,
    *,
    at: datetime | None = None,
) -> CorrectionApprovalRecord:
    if target not in ALLOWED_CORRECTION_TRANSITIONS[record.status]:
        raise ValueError(f"Invalid correction transition: {record.status} -> {target}")
    timestamp = at or datetime.now(timezone.utc)
    updates: dict[str, Any] = {"status": target}
    if target is CorrectionStatus.APPROVED:
        required = {
            "official_source_verified": record.official_source_verified,
            "document_id": bool(record.document_id),
            "source_locator": bool(
                record.source_page is not None
                or record.source_section
                or record.source_table
            ),
            "zone": bool(record.zone_id or record.subdistrict_id),
            "adoption_currentness_verified": record.adoption_currentness_verified,
            "reviewed_by": bool(record.reviewed_by),
            "before_after_diff": (
                record.before_value is not None and bool(record.proposed_change)
            ),
            "correction_reason": bool(record.correction_reason),
            "affected_findings": bool(record.affected_finding_ids),
            "golden_cases_rerun": record.golden_cases_rerun,
        }
        missing = [name for name, satisfied in required.items() if not satisfied]
        if missing:
            raise ValueError(f"Correction approval requirements missing: {missing}")
        updates["approved_at"] = timestamp
    if target is CorrectionStatus.PUBLISHED:
        if record.approved_at is None:
            raise ValueError("Only timestamped approved corrections can publish.")
        if not record.rollback_reference:
            raise ValueError("Published corrections require a rollback_reference.")
        updates["published_at"] = timestamp
    return record.model_copy(update=updates)


class CorrectionApprovalStore:
    """Append-only snapshots; history is never overwritten."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def append(self, record: CorrectionApprovalRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(record.model_dump_json() + "\n")

    def history(self, correction_id: str | None = None) -> list[CorrectionApprovalRecord]:
        if not self.path.exists():
            return []
        records = [
            CorrectionApprovalRecord.model_validate_json(line)
            for line in self.path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        return [
            item for item in records
            if correction_id is None or item.correction_id == correction_id
        ]

    def production_records(self) -> list[CorrectionApprovalRecord]:
        latest: dict[str, CorrectionApprovalRecord] = {}
        for item in self.history():
            latest[item.correction_id] = item
        return [
            item for item in latest.values()
            if item.status is CorrectionStatus.PUBLISHED
        ]
