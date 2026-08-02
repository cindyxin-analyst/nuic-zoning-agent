from __future__ import annotations

import os

import pytest

from src.agent.demo_orchestrator import retrieve_live_zoning_context
from src.property_qa import answer_property_question, property_context_from_demo_result
from src.schemas.property_qa import PropertyQuestionResolutionMode


def test_phase15_1_required_offline_acceptance_cases_have_claims():
    cases = [
        ("285 Liberty Ave, Jersey City, NJ", "What can I build here?"),
        ("158 Glenwood Ave, Jersey City, NJ", "How many stories are allowed?"),
        ("127-129 Warner Ave, Jersey City, NJ", "What uses are permitted?"),
        ("2859 Kennedy Blvd, Jersey City, NJ", "What is the maximum building height?"),
        ("14 W Hamilton Pl, Jersey City, NJ", "Are there historic restrictions?"),
    ]
    for address, question in cases:
        response = answer_property_question(
            address=address,
            question=question,
            resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
            top_k_per_topic=5,
        )
        assert response.answer
        assert response.answer_claims
        assert response.supporting_sources
        assert "partially answered from scoped applicable sources" not in response.answer


@pytest.mark.live_network
@pytest.mark.skipif(os.getenv("RUN_LIVE_NETWORK_TESTS") != "1", reason="Set RUN_LIVE_NETWORK_TESTS=1")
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
def test_phase15_1_live_context_routes_through_unified_service(address: str, question: str, expected_document: str):
    context = retrieve_live_zoning_context(address)
    property_record, zoning_record = property_context_from_demo_result(context, address=address)
    response = answer_property_question(
        property_record=property_record,
        zoning_record=zoning_record,
        question=question,
        top_k_per_topic=5,
    )

    assert expected_document in response.audit_metadata.applicable_document_ids
    assert response.answer_claims
