from __future__ import annotations

import pytest

from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode, UnifiedAnswerStatus


@pytest.mark.parametrize(
    ("address", "question", "expected_document"),
    [
        ("285 Liberty Ave, Jersey City, NJ", "What can I build here?", "jersey_city_ldo"),
        ("158 Glenwood Ave, Jersey City, NJ", "How many stories are allowed?", "jersey_city_ldo"),
        ("127-129 Warner Ave, Jersey City, NJ", "What uses are permitted?", "jackson_hill_rdp"),
        ("2859 Kennedy Blvd, Jersey City, NJ", "What is the maximum building height?", "journal_square_2060_rdp"),
        ("14 W Hamilton Pl, Jersey City, NJ", "Are there historic restrictions?", "jersey_city_ldo"),
    ],
)
def test_required_addresses_use_one_unified_service(address: str, question: str, expected_document: str):
    response = answer_property_question(
        address=address,
        question=question,
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )

    assert response.answer_status in {
        UnifiedAnswerStatus.ANSWERED,
        UnifiedAnswerStatus.PARTIALLY_ANSWERED,
    }
    assert expected_document in response.audit_metadata.applicable_document_ids
    assert response.answer
    assert response.supporting_sources
    assert response.important_notes
