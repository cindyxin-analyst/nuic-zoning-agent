from __future__ import annotations

from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode


def test_applicable_evidence_and_excluded_documents_are_separate():
    response = answer_property_question(
        address="127-129 Warner Ave, Jersey City, NJ",
        question="What uses are permitted?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=3,
    )

    applicable_ids = {document["document_id"] for document in response.applicable_documents}
    assert "jackson_hill_rdp" in applicable_ids
    assert "jackson_hill_p2023_0090" in applicable_ids
    assert response.evidence_document_ids == ["jackson_hill_rdp"]
    assert "jackson_hill_p2023_0090" not in response.evidence_document_ids


def test_unverified_jackson_hill_amendment_is_excluded_with_reason():
    response = answer_property_question(
        address="127-129 Warner Ave, Jersey City, NJ",
        question="What uses are permitted?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=3,
    )
    excluded = {document.document_id: document for document in response.excluded_documents}

    assert excluded["jackson_hill_p2023_0090"].reason == "unverified_legal_relationship"
    assert "excluded from controlling evidence" in excluded["jackson_hill_p2023_0090"].user_facing_note
    assert any("P2023-0090" in note for note in response.important_notes)


def test_official_map_is_excluded_from_evidence_documents():
    response = answer_property_question(
        address="285 Liberty Ave, Jersey City, NJ",
        question="What can I build here?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )

    assert "jersey_city_zoning_map" not in response.evidence_document_ids
    assert any(document.reason == "not_regulatory_text_evidence" for document in response.excluded_documents)
