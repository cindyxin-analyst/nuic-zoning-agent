from __future__ import annotations

import pytest

from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode, UnifiedAnswerStatus


def test_unified_service_answers_base_zoning_without_document_id():
    response = answer_property_question(
        address="285 Liberty Ave, Jersey City, NJ",
        question="What can I build here?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )

    assert response.answer_status == UnifiedAnswerStatus.PARTIALLY_ANSWERED
    assert response.audit_metadata.applicable_document_ids == ["jersey_city_ldo"]
    assert response.answer
    assert response.supporting_sources
    assert response.important_notes
    assert response.property_context_summary.base_zoning["zone"] == "R-1"


def test_question_validation_rejects_blank_question():
    with pytest.raises(ValueError, match="question"):
        answer_property_question(
            address="285 Liberty Ave, Jersey City, NJ",
            question="   ",
            resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        )
