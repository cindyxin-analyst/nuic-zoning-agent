import pytest

from src.evidence_retrieval import ResolutionStatus, Topic
from src.evidence_validation import (
    CorrectionRecord,
    CorrectionStore,
    RuleFinding,
    SourceCitation,
    validate_rule_finding,
)


def _finding(**updates):
    data = dict(
        topic=Topic.MAX_STORIES,
        status=ResolutionStatus.VERIFIED,
        value=5,
        normalized_value=5,
        unit="stories",
        conditions=["For lots at least 5,000 square feet"],
        applicable_zone="Zone 1",
        controlling_document_id="plan",
        citations=[SourceCitation(
            source_id="s1", document_id="plan", document_title="Plan",
            source_type="native_pdf", section_path=["Bulk"],
            pdf_page_number=12, table_title="Table 1.1",
            excerpt="For lots at least 5,000 square feet: 5 stories.",
        )],
        extraction_method="table",
        confidence=0.98,
        table_row=1,
        table_column=2,
    )
    data.update(updates)
    return RuleFinding(**data)


def _context(**updates):
    data = dict(
        controlling_document_ids=["plan"],
        current_document_ids=["plan"],
        applicable_zone="Zone 1",
        expected_conditions={"max_stories": ["lots at least 5,000 square feet"]},
    )
    data.update(updates)
    return data


def test_wrong_zone_and_missing_condition_are_rejected():
    assert "wrong_zone" in validate_rule_finding(
        _finding(applicable_zone="Zone 2"), _context()
    ).reasons
    assert "condition_not_preserved" in validate_rule_finding(
        _finding(conditions=[]), _context()
    ).reasons


def test_low_confidence_ocr_number_is_rejected():
    result = validate_rule_finding(
        _finding(extraction_method="ocr", ocr_confidence=0.81), _context()
    )
    assert result.accepted is False
    assert "low_ocr_confidence" in result.reasons


def test_no_requirement_is_not_treated_as_missing():
    finding = _finding(
        status=ResolutionStatus.NO_REQUIREMENT, value=None,
        normalized_value=None, citations=[],
    )
    assert validate_rule_finding(finding, _context(expected_conditions={})).accepted


def test_unapproved_correction_never_enters_production(tmp_path):
    store = CorrectionStore(tmp_path / "corrections.jsonl")
    store.append(CorrectionRecord(
        case_id="case-1", question="Height?", incorrect_answer="4",
        corrected_answer="5", root_cause="table retrieval",
        correction_type="parser", approved=False,
    ))
    assert len(store.history()) == 1
    assert store.production_corrections() == []


def test_approved_correction_requires_reviewer_and_regression():
    with pytest.raises(ValueError):
        CorrectionRecord(
            case_id="case-1", question="Height?", incorrect_answer="4",
            corrected_answer="5", root_cause="table retrieval",
            correction_type="parser", approved=True,
        )
