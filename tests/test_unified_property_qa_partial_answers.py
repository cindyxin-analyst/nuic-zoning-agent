from __future__ import annotations

from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode, UnifiedAnswerStatus


def test_partial_answer_preserves_answered_topics_and_notes_blockers():
    response = answer_property_question(
        address="285 Liberty Ave, Jersey City, NJ",
        question="What can I build here?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )
    statuses = {topic.answer_status for topic in response.topic_results}

    assert response.answer_status == UnifiedAnswerStatus.PARTIALLY_ANSWERED
    assert "answered" in statuses or "partial_currency_unresolved" in statuses
    assert "blocked_missing_section" in statuses
    assert "requires_project_details" in statuses
    assert any("zoning_permit" in note for note in response.important_notes)


def test_unresolved_currency_keeps_valid_as_of_null():
    response = answer_property_question(
        address="158 Glenwood Ave, Jersey City, NJ",
        question="How many stories are allowed?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )

    assert response.audit_metadata.valid_as_of is None
    assert response.audit_metadata.audit_as_of is not None
