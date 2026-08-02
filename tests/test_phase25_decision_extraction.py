from __future__ import annotations

from datetime import date

from src.planning_precedents.decision import resolve_case_decision
from src.planning_precedents.discovery import classify_case_document
from src.planning_precedents.extraction import extract_precedent_case


def final_doc(doc_id="resolution", title="Final Resolution", language="Approved",
              role_final=True, adoption=date(2025, 1, 1), supersedes=None):
    raw = {
        "document_id": doc_id, "title": title, "official_metadata_final": role_final,
        "adoption_date": adoption, "decision_language": language, "case_number": "P1",
        "address": "1 Main St", "block": "1", "lots": ["2"], "board_type": "Planning Board",
        "supersedes_document_id": supersedes,
    }
    return raw, classify_case_document(raw, "c1")


def app():
    return {"case_id": "c1", "case_number": "P1", "address": "1 Main St",
            "block": "1", "lots": ["2"], "board_type": "Planning Board",
            "zoning_district": "R-1", "redevelopment_plan": "Plan A"}


def test_final_resolution_verifies_decision():
    _, doc = final_doc()
    assert resolve_case_decision([doc], **{
        "case_number": "P1", "address": "1 Main St", "block": "1",
        "lots": ["2"], "board_type": "Planning Board",
    })["final_decision_status"] == "Verified Approved"


def test_memorializing_resolution_preferred():
    _, first = final_doc("r1", "Final Resolution", "Approved")
    _, second = final_doc("r2", "Memorializing Resolution", "Approved with conditions")
    result = resolve_case_decision([first, second])
    assert result["controlling_document_id"] == "r2"
    assert result["final_decision_status"] == "Verified Approved With Conditions"


def test_later_resolution_supersedes_earlier_record():
    _, first = final_doc("r1", adoption=date(2024, 1, 1))
    _, second = final_doc("r2", language="Denied", adoption=date(2025, 1, 1), supersedes="r1")
    assert resolve_case_decision([first, second])["final_decision_status"] == "Verified Denied"


def raw_fields(doc_id, role, **fields):
    return {
        "document_id": doc_id, "title": "Application" if role == "application_form" else "Final Resolution",
        "authority_role": role, "extracted_fields": {
            key: {"value": value, "page": 2, "section": "Proposal", "excerpt": f"{key}: {value}"}
            for key, value in fields.items()
        },
    }


def test_extract_address_block_lot():
    case = extract_precedent_case(app(), [], [])
    assert (case.address, case.block, case.lots) == ("1 Main St", "1", ["2"])


def test_extract_zoning_and_rdp():
    case = extract_precedent_case(app(), [], [])
    assert case.zoning_district == "R-1" and case.redevelopment_plan == "Plan A"


def test_extract_units_stories_height():
    raw = raw_fields("a", "application_form", proposed_units=20, proposed_stories=5, proposed_height_ft=60)
    case = extract_precedent_case(app(), [], [raw])
    assert (case.proposed_units, case.proposed_stories, case.proposed_height_ft) == (20, 5, 60)


def test_extract_parking_and_gfa():
    raw = raw_fields("a", "application_form", proposed_parking_spaces=10, proposed_gfa_sqft=30000)
    case = extract_precedent_case(app(), [], [raw])
    assert case.proposed_parking_spaces == 10 and case.proposed_gfa_sqft == 30000


def relief(kind):
    return {
        "relief_type": kind, "source_page": 3, "source_excerpt": kind,
        "verification_status": "Verified",
    }


def test_extract_variances():
    raw = {"document_id": "a", "requested_variances": [relief("height")]}
    assert extract_precedent_case(app(), [], [raw]).requested_variances[0].relief_type == "height"


def test_extract_deviations():
    raw = {"document_id": "a", "requested_deviations": [relief("setback")]}
    assert extract_precedent_case(app(), [], [raw]).requested_deviations


def test_extract_waivers():
    raw = {"document_id": "a", "requested_waivers": [relief("parking")]}
    assert extract_precedent_case(app(), [], [raw]).requested_waivers


def test_extract_approval_conditions():
    raw, doc = final_doc()
    raw["approval_conditions"] = [{
        "condition_text": "Revise landscaping", "source_page": 4,
        "source_excerpt": "Revise landscaping", "verification_status": "Verified",
    }]
    case = extract_precedent_case(app(), [doc], [raw])
    assert case.approval_conditions[0].condition_text == "Revise landscaping"


def test_numeric_fields_keep_page_lineage():
    raw = raw_fields("a", "application_form", proposed_units=20)
    case = extract_precedent_case(app(), [], [raw])
    assert case.numeric_lineage["proposed_units"].source_page == 2
    assert case.numeric_lineage["proposed_units"].source_document_id == "a"


def test_cross_document_conflict():
    raws = [raw_fields("a", "application_form", proposed_units=20),
            raw_fields("r", "final_adopted_resolution", proposed_units=18)]
    case = extract_precedent_case(app(), [], raws)
    assert case.conflicts[0].resolution_status == "resolved_by_document_authority"


def test_final_resolution_value_preferred():
    raws = [raw_fields("a", "application_form", proposed_units=20),
            raw_fields("r", "final_adopted_resolution", proposed_units=18)]
    assert extract_precedent_case(app(), [], raws).proposed_units == 18


def test_unresolved_conflict_requires_manual_review():
    raws = [raw_fields("r1", "final_adopted_resolution", proposed_units=18),
            raw_fields("r2", "final_adopted_resolution", proposed_units=19)]
    assert extract_precedent_case(app(), [], raws).extraction_status == "Requires Manual Review"


def test_missing_decision_returns_not_verified():
    assert extract_precedent_case(app(), [], []).final_decision_status == "Not Verified"


def test_staff_recommendation_not_called_approval():
    record = {**app(), "staff_recommendation": "Recommend approval"}
    assert extract_precedent_case(record, [], []).final_decision_status == "Not Verified"


def test_supporting_source_has_case_page_and_role():
    raw, doc = final_doc()
    case = extract_precedent_case(app(), [doc], [raw])
    citation = case.source_citations[0]
    assert citation.case_number == "P1"
    assert citation.pdf_page_number == 1
    assert citation.authority_role == "final_adopted_resolution"
