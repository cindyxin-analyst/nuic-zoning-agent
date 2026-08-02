from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from src.property_question_topics import PropertyQuestionTopic
from src.schemas.property_rules import RuleFinding, SourceCitation


def _citation() -> SourceCitation:
    return SourceCitation(
        source_id="plan-p12",
        document_id="plan",
        source_title="Official Plan",
        source_type="pdf",
        official_url="https://example.gov/plan.pdf",
        pdf_page_number=12,
        excerpt="No minimum side yard shall be required.",
        retrieved_at=datetime.now(timezone.utc),
    )


def test_explicit_zero_requirement_is_not_missing():
    finding = RuleFinding(
        topic=PropertyQuestionTopic.SIDE_SETBACK,
        resolution_status="no_requirement",
        value=0,
        unit="feet",
        controlling_document_id="plan",
        citations=[_citation()],
        extraction_method="table",
        confidence="high",
    )
    assert finding.resolution_status == "no_requirement"
    assert finding.value == 0


def test_verified_rule_requires_a_citation():
    with pytest.raises(ValidationError):
        RuleFinding(
            topic=PropertyQuestionTopic.FAR,
            resolution_status="not_regulated",
            value="Envelope controlled",
            controlling_document_id="plan",
            extraction_method="deterministic",
            confidence="high",
        )


def test_pdf_citation_requires_one_based_page():
    with pytest.raises(ValidationError):
        SourceCitation(
            source_id="bad",
            document_id="plan",
            source_title="Official Plan",
            source_type="pdf",
            excerpt="Maximum height is 55 feet.",
        )
