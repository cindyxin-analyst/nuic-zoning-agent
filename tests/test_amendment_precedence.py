from __future__ import annotations

from src.amendment_precedence import select_effective_evidence


def test_verified_applicable_amendment_supersedes_original():
    documents = {
        "plan": {"document_type": "redevelopment_plan"},
        "amd": {"document_type": "redevelopment_plan_amendment", "amends_document_id": "plan",
                "amendment_relationship_status": "verified", "affected_zones": ["Zone 1"],
                "affected_rule_categories": ["height"], "supersedes_section_ids": ["old"]},
    }
    result = select_effective_evidence([
        {"document_id": "plan", "section_id": "old", "chunk_id": "1", "document_priority": 1},
        {"document_id": "amd", "section_id": "new", "chunk_id": "2", "document_priority": 2},
    ], documents, subdistrict="Zone 1", question_category="height")
    assert [item["document_id"] for item in result.evidence] == ["amd"]
    assert result.evidence[0]["assertion_value_origin"] == "amendment"


def test_unverified_or_wrong_zone_amendment_is_not_effective():
    evidence = [{"document_id": "amd", "section_id": "new", "chunk_id": "2"}]
    unknown = select_effective_evidence(evidence, {"amd": {
        "document_type": "redevelopment_plan_amendment", "amends_document_id": "plan",
        "amendment_relationship_status": "unverified"}}, subdistrict="Zone 1", question_category="height")
    assert not unknown.evidence and unknown.diagnostics == ["unresolved_amendment_relationship:amd"]
    wrong_zone = select_effective_evidence(evidence, {"amd": {
        "document_type": "redevelopment_plan_amendment", "amends_document_id": "plan",
        "amendment_relationship_status": "verified", "affected_zones": ["Zone 2"]}}, subdistrict="Zone 1", question_category="height")
    assert not wrong_zone.evidence
