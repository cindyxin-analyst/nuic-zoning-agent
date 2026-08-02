from __future__ import annotations

from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode


def test_every_answer_claim_has_valid_citations_and_sources():
    response = answer_property_question(
        address="2859 Kennedy Blvd, Jersey City, NJ",
        question="What is the maximum building height?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=3,
    )
    citation_numbers = {source.citation_number for source in response.supporting_sources}

    assert response.answer_claims
    for claim in response.answer_claims:
        assert claim.source_indexes
        assert claim.citation_numbers
        assert set(claim.citation_numbers) <= citation_numbers
        for number in claim.citation_numbers:
            assert f"[{number}]" in response.answer


def test_citation_numbers_are_consecutive_after_source_deduplication():
    response = answer_property_question(
        address="127-129 Warner Ave, Jersey City, NJ",
        question="What uses are permitted?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=4,
    )

    assert [source.citation_number for source in response.supporting_sources] == list(
        range(1, len(response.supporting_sources) + 1)
    )
