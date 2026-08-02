from __future__ import annotations

from src.property_qa import answer_property_question, property_question_endpoint
from src.schemas.property_qa import PropertyQuestionResolutionMode, UnifiedAnswerStatus


def test_phase15_response_has_answer_sources_notes_and_aligned_citations():
    response = answer_property_question(
        address="2859 Kennedy Blvd, Jersey City, NJ",
        question="What is the maximum building height?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=3,
    )
    citation_numbers = [source.citation_number for source in response.supporting_sources]

    assert response.answer
    assert response.supporting_sources
    assert response.important_notes
    assert citation_numbers == list(range(1, len(citation_numbers) + 1))
    assert "[1]" in response.answer


def test_phase15_partial_case_is_not_500_or_empty():
    response = property_question_endpoint(
        {
            "address": "285 Liberty Ave, Jersey City, NJ",
            "question": "What can I build here?",
            "resolution_mode": "test_fixture",
        }
    )

    assert response["answer_status"] == UnifiedAnswerStatus.PARTIALLY_ANSWERED.value
    assert response["answer"]
    assert response["topic_results"]
    assert any(topic["answer_status"] == "blocked_missing_section" for topic in response["topic_results"])


def test_phase15_final_response_does_not_expose_internal_scores_or_local_paths():
    response = answer_property_question(
        address="127-129 Warner Ave, Jersey City, NJ",
        question="What uses are permitted?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )
    dumped = response.model_dump_json()

    assert "raw_score" not in dumped
    assert "internal_score" not in dumped
    assert "storage/raw_pdfs" not in dumped
    assert "E:\\\\" not in dumped
