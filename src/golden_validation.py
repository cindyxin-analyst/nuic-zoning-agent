from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from hashlib import sha256
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GoldenCaseStatus(str, Enum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    REVIEWED = "reviewed"
    REJECTED = "rejected"
    STALE = "stale"


class GoldenCaseCategory(str, Enum):
    BASE_ZONING = "base_zoning"
    REDEVELOPMENT_PLAN = "redevelopment_plan"
    AMENDMENT_OVERRIDE = "amendment_override"
    HISTORIC = "historic"
    OVERLAY = "overlay"
    SCANNED_PDF = "scanned_pdf"
    SOURCE_CONFLICT = "source_conflict"
    MISSING_INFORMATION = "missing_information"
    PARKING = "parking"
    IRREGULAR_PARCEL = "irregular_parcel"
    BUILDABLE_CONCEPT = "buildable_concept"


class GoldenExpectedDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    checksum: str
    document_version: str | None = None
    authority_type: str
    adoption_status: str
    effective_date: date
    amendment_inventory_hash: str | None = None


class GoldenExpectedZone(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    zone_id: str
    subdistrict_id: str | None = None
    crosswalk_hash: str | None = None


class GoldenExpectedFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: str
    status: str
    value: Any
    unit: str | None = None
    conditions: list[str] = Field(default_factory=list)
    exceptions: list[str] = Field(default_factory=list)
    pdf_page_index: int = Field(ge=0)
    pdf_page_number: int = Field(ge=1)
    printed_page_label: str | None = None
    section_identifier: str
    table_title: str | None = None
    table_row: int | None = None
    table_column: int | None = None
    expected_excerpt: str
    citation_source_hash: str


class GoldenHumanReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewed: bool = False
    reviewer_id: str | None = None
    reviewed_at: datetime | None = None
    source_currentness_confirmed: bool = False
    amendment_reconciliation_confirmed: bool = False
    zone_crosswalk_confirmed: bool = False
    review_notes: str | None = None
    reviewer_type: str = "human"


class ProductionGoldenCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = "production-golden-case-v1"
    case_id: str
    status: GoldenCaseStatus
    address: str
    question: str
    category: GoldenCaseCategory
    parcel: dict[str, str | None]
    expected_documents: list[GoldenExpectedDocument]
    expected_zone: GoldenExpectedZone
    expected_findings: list[GoldenExpectedFinding]
    expected_final_status: str
    human_review: GoldenHumanReview

    def reviewed_eligibility_errors(self, fixture_root: Path) -> list[str]:
        if self.status is not GoldenCaseStatus.REVIEWED:
            return ["CASE_NOT_REVIEWED"]
        errors: list[str] = []
        review = self.human_review
        if (
            not review.reviewed or not review.reviewer_id or not review.reviewed_at
            or review.reviewer_type != "human"
        ):
            errors.append("HUMAN_REVIEW_INCOMPLETE")
        if not review.source_currentness_confirmed:
            errors.append("CURRENTNESS_NOT_CONFIRMED")
        if not review.amendment_reconciliation_confirmed:
            errors.append("AMENDMENTS_NOT_RECONCILED")
        if not review.zone_crosswalk_confirmed:
            errors.append("ZONE_CROSSWALK_NOT_CONFIRMED")
        for document in self.expected_documents:
            fixture = fixture_root / f"{document.document_id}.pdf"
            if not fixture.is_file():
                errors.append(f"FIXTURE_MISSING:{document.document_id}")
            elif sha256(fixture.read_bytes()).hexdigest() != document.checksum:
                errors.append(f"FIXTURE_CHECKSUM_MISMATCH:{document.document_id}")
        for finding in self.expected_findings:
            if (
                finding.pdf_page_number != finding.pdf_page_index + 1
                or not finding.section_identifier.strip()
                or not finding.expected_excerpt.strip()
                or not finding.citation_source_hash
            ):
                errors.append(f"CITATION_INCOMPLETE:{finding.topic}")
        return errors

    def stale_reasons(
        self, *, current_document_checksums: dict[str, str],
        schema_version: str = "production-golden-case-v1",
    ) -> list[str]:
        reasons = []
        if self.schema_version != schema_version:
            reasons.append("GOLDEN_SCHEMA_CHANGED")
        for document in self.expected_documents:
            if current_document_checksums.get(document.document_id) != document.checksum:
                reasons.append(f"DOCUMENT_CHECKSUM_CHANGED:{document.document_id}")
        return reasons


class ProductionGoldenCounts(BaseModel):
    reviewed_case_count: int = 0
    draft_case_count: int = 0
    stale_case_count: int = 0
    rejected_case_count: int = 0
    in_review_case_count: int = 0


def count_golden_cases(cases: list[ProductionGoldenCase]) -> ProductionGoldenCounts:
    counts = {status.value: 0 for status in GoldenCaseStatus}
    for case in cases:
        counts[case.status.value] += 1
    return ProductionGoldenCounts(
        reviewed_case_count=counts["reviewed"],
        draft_case_count=counts["draft"],
        stale_case_count=counts["stale"],
        rejected_case_count=counts["rejected"],
        in_review_case_count=counts["in_review"],
    )


def to_legacy_golden_case(case: ProductionGoldenCase):
    """Explicit adapter; the existing evaluation public schema remains unchanged."""
    from src.evaluation import GoldenCase
    from src.evidence_retrieval import Topic

    return GoldenCase(
        case_id=case.case_id,
        address=case.address,
        question=case.question,
        expected_documents=[item.document_id for item in case.expected_documents],
        expected_zone=case.expected_zone.zone_id,
        expected_topics=[Topic(item.topic) for item in case.expected_findings],
        expected_findings=[item.model_dump(mode="json") for item in case.expected_findings],
        expected_status=case.expected_final_status,
        group=case.category.value,
        human_reviewed=case.human_review.reviewed,
        status=case.status.value,
    )
