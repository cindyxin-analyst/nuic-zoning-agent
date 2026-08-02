from __future__ import annotations

from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode, UnifiedAnswerStatus


def test_what_can_i_build_answer_contains_substantive_claims_not_status_template():
    response = answer_property_question(
        address="285 Liberty Ave, Jersey City, NJ",
        question="What can I build here?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=3,
    )

    assert response.answer_status == UnifiedAnswerStatus.PARTIALLY_ANSWERED
    assert "The question is partially answered from scoped applicable sources" not in response.answer
    assert "Potential use rules" in response.answer
    assert "story-limit" in response.answer
    assert "zoning_permit" in response.answer
    assert response.answer_claims


def test_simple_story_question_directly_identifies_governing_story_provision():
    response = answer_property_question(
        address="158 Glenwood Ave, Jersey City, NJ",
        question="How many stories are allowed?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=5,
    )

    assert "story-limit question is governed" in response.answer
    assert "§345-43" in response.answer
    assert "currency/currentness" in response.answer
    assert response.answer_claims[0].topic == "maximum_stories"


def test_partial_answer_retains_supported_claims():
    response = answer_property_question(
        address="285 Liberty Ave, Jersey City, NJ",
        question="What can I build here?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )

    assert response.answer_status == UnifiedAnswerStatus.PARTIALLY_ANSWERED
    assert response.answer_claims
    assert all(claim.citation_numbers for claim in response.answer_claims)
