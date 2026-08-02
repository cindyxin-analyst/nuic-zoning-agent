from __future__ import annotations

from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode


def test_phase15_1_historic_answer_includes_named_context_and_review_note():
    response = answer_property_question(
        address="14 W Hamilton Pl, Jersey City, NJ",
        question="Are there historic restrictions?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=4,
    )

    assert "Hamilton Park Historic District" in response.answer
    assert "possible review" in response.answer
    assert any("S345-58" in section for topic in response.topic_results for section in topic.section_ids)
    assert any("S345-59.6" in section for topic in response.topic_results for section in topic.section_ids)
    assert any("S345-71" in section for topic in response.topic_results for section in topic.section_ids)


def test_phase15_1_jackson_unverified_amendment_is_not_a_claim_source():
    response = answer_property_question(
        address="127-129 Warner Ave, Jersey City, NJ",
        question="What uses are permitted?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=3,
    )

    assert "jackson_hill_p2023_0090" in {document.document_id for document in response.excluded_documents}
    assert all("jackson_hill_p2023_0090" not in claim.source_indexes for claim in response.answer_claims)
    assert response.evidence_document_ids == ["jackson_hill_rdp"]
