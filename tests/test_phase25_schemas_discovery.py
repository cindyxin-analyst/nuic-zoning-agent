from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from src.external_sources.registry import get_planning_source_registry
from src.planning_precedents.discovery import (
    PlanningResourceLimitError, PlanningSourceError, canonical_case_id,
    classify_case_document, discover_case_documents, discover_planning_applications,
)
from src.schemas.planning_precedent import (
    ApprovalCondition, PrecedentCase, PrecedentReliefRequest,
)
from src.settings import Settings


def test_precedent_case_schema():
    case = PrecedentCase(case_id="c1", final_decision_status="Not Verified")
    assert case.municipality == "Jersey City"
    assert case.source_documents == []


def test_relief_request_schema():
    relief = PrecedentReliefRequest(
        relief_type="height variance", source_document_id="d1", source_page=2,
        source_excerpt="35 required, 45 proposed", verification_status="Verified",
    )
    assert relief.source_page == 2


def test_approval_condition_schema():
    item = ApprovalCondition(
        condition_text="Revise landscaping", source_document_id="r1",
        source_excerpt="Applicant shall revise landscaping.", verification_status="Verified",
    )
    assert item.condition_text


def test_controlled_decision_statuses():
    allowed = (
        "Verified Approved", "Verified Approved With Conditions", "Verified Denied",
        "Verified Withdrawn", "Verified Dismissed", "Verified Continued",
        "Not Verified", "Conflicting Records", "Source Unavailable",
    )
    for status in allowed:
        assert PrecedentCase(case_id=status, final_decision_status=status).final_decision_status == status
    with pytest.raises(ValidationError):
        PrecedentCase(case_id="bad", final_decision_status="Approved by staff")


def test_application_source_registered():
    sources = get_planning_source_registry()
    assert {source.board_type for source in sources} >= {"Planning Board", "Zoning Board of Adjustment"}
    assert all(source.required_for_startup is False for source in sources)


class Transport:
    def __init__(self, pages): self.pages = iter(pages)
    def get_page(self, source_id, params): return next(self.pages)


def record(case_number, address="1 Main St"):
    return {"case_number": case_number, "address": address, "block": "1", "lots": ["2"]}


def test_application_discovery_pagination():
    result = discover_planning_applications({}, source_ids=["jersey_city_planning_board_applications"],
        transport=Transport([
            {"results": [record("P1")], "has_more": True, "next_offset": 1},
            {"results": [record("P2")]},
        ]))
    assert [item["case_number"] for item in result] == ["P1", "P2"]


def test_application_discovery_deduplicates():
    duplicate = record("P1")
    result = discover_planning_applications({}, source_ids=["a", "b"],
        transport=Transport([{"results": [duplicate]}, {"results": [duplicate]}]))
    assert len(result) == 1
    assert result[0]["source_ids"] == ["a", "b"]


def test_unregistered_url_rejected():
    with pytest.raises(PlanningSourceError):
        discover_planning_applications({"source_url": "https://evil.test"})


def test_document_limit_enforced():
    settings = Settings(max_documents_per_case=1)
    with pytest.raises(PlanningResourceLimitError):
        discover_case_documents({"case_id": "c", "documents": [{"title": "A"}, {"title": "B"}]},
                                settings=settings)


def test_total_download_limit_enforced():
    settings = Settings(max_total_download_mb=1, max_document_size_mb=2)
    with pytest.raises(PlanningResourceLimitError):
        discover_case_documents({"case_id": "c", "documents": [
            {"title": "A", "size_bytes": 700000}, {"title": "B", "size_bytes": 700000},
        ]}, settings=settings)


def test_application_document_classification():
    doc = classify_case_document({"title": "General Development Application"}, "c")
    assert doc.document_type == "application_form"
    assert not doc.is_final_decision_document


def test_resolution_candidate_classification():
    doc = classify_case_document({
        "title": "Resolution", "official_metadata_final": True,
        "adoption_date": date(2025, 1, 1), "decision_language": "Approved",
    }, "c")
    assert doc.is_final_decision_document


def test_draft_resolution_not_final():
    doc = classify_case_document({
        "title": "Draft Resolution", "official_metadata_final": True,
        "adoption_date": date(2025, 1, 1), "decision_language": "Approved",
    }, "c")
    assert doc.is_draft and not doc.is_final_decision_document


def test_staff_memo_not_final_decision():
    assert not classify_case_document({
        "title": "Staff Memo", "content_preview": "recommended for approval",
    }, "c").is_final_decision_document


def test_agenda_not_final_decision():
    assert not classify_case_document({
        "title": "Planning Board Agenda", "content_preview": "hearing scheduled",
    }, "c").is_final_decision_document
