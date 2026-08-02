import pytest

from src.evidence_retrieval import ResolutionStatus, Topic
from src.evidence_validation import (
    RuleFinding, SourceCitation, validate_rule_finding,
)


def _finding(**updates):
    payload = dict(
        topic=Topic.MAX_HEIGHT,
        status=ResolutionStatus.VERIFIED,
        value=45,
        normalized_value=45,
        unit="feet",
        conditions=["Only for Zone 1 lots at least 5,000 square feet"],
        applicable_zone="Zone 1",
        controlling_document_id="plan",
        citations=[SourceCitation(
            source_id="p12-b4", document_id="plan", document_title="Plan",
            source_type="native_pdf", section_path=["Zone 1", "Bulk"],
            pdf_page_number=12, table_title="Table 1.1",
            excerpt="Zone 1 lots at least 5,000 square feet: maximum 45 feet.",
        )],
        extraction_method="table",
        confidence=0.99,
        table_row=1,
        table_column=2,
    )
    payload.update(updates)
    return RuleFinding(**payload)


CONTEXT = {
    "controlling_document_ids": ["plan"],
    "current_document_ids": ["plan"],
    "applicable_zone": "Zone 1",
    "expected_conditions": {
        "max_height": ["Zone 1 lots at least 5,000 square feet"]
    },
}


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        ({"applicable_zone": "Zone 2"}, "wrong_zone"),
        ({"controlling_document_id": "unrelated"}, "wrong_controlling_document"),
        ({"conditions": []}, "condition_not_preserved"),
        ({"value": 85, "normalized_value": 85}, "numeric_value_not_in_excerpt"),
        ({"citations": []}, "citation_required"),
        ({"extraction_method": "ocr", "ocr_confidence": 0.80}, "low_ocr_confidence"),
        ({"table_column": None}, "table_mapping_incomplete"),
    ],
)
def test_validator_kills_evidence_mutations(mutation, reason):
    result = validate_rule_finding(_finding(**mutation), CONTEXT)
    assert result.accepted is False
    assert reason in result.reasons


def test_superseded_document_mutation_is_rejected():
    context = {**CONTEXT, "superseded_document_ids": ["plan"]}
    result = validate_rule_finding(_finding(), context)
    assert "superseded_document" in result.reasons
