from __future__ import annotations

import pytest

from src.document_resolver import resolve_applicable_documents
from src.evidence_guardrails import (
    RetrievalScopeViolation,
    scope_from_resolution,
    validate_answer_evidence,
    validate_retrieved_chunks,
)
from src.property_qa import answer_property_question
from src.schemas.property import PropertyRecord, ZoningRecord
from src.schemas.property_qa import (
    AnswerClaim,
    PropertyQuestionResolutionMode,
    UnifiedSupportingSource,
)


def _scope(**zoning):
    resolution = resolve_applicable_documents(
        property_record=PropertyRecord(
            normalized_address="Phase 17 fixture", source_name="test"
        ),
        zoning_record=ZoningRecord(**zoning),
    )
    return scope_from_resolution(resolution)


def _answer(address: str, question: str):
    return answer_property_question(
        address=address,
        question=question,
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=3,
    )


def test_jackson_hill_uses_only_jackson_hill_documents():
    response = _answer("127-129 Warner Ave, Jersey City, NJ", "What uses are permitted?")
    assert "jackson_hill_rdp" in response.audit_metadata.applicable_document_ids
    assert {source.document_id for source in response.supporting_sources} <= set(
        response.audit_metadata.applicable_document_ids
    )
    assert "journal_square_2060_rdp" not in response.evidence_document_ids


def test_journal_square_does_not_use_jackson_hill():
    response = _answer(
        "2859 Kennedy Blvd, Jersey City, NJ",
        "What is the maximum building height?",
    )
    assert "journal_square_2060_rdp" in response.audit_metadata.applicable_document_ids
    assert "jackson_hill_rdp" not in response.evidence_document_ids
    assert all(
        source.document_id != "jackson_hill_rdp"
        for source in response.supporting_sources
    )


def test_r1_does_not_use_redevelopment_documents():
    scope = _scope(base_zone="R-1")
    assert scope.applicable_document_ids == ("jersey_city_ldo",)
    assert not scope.redevelopment_document_ids


def test_every_finding_has_source():
    response = _answer("127-129 Warner Ave, Jersey City, NJ", "What uses are permitted?")
    assert response.answer_claims
    assert all(claim.citation_numbers and claim.source_indexes for claim in response.answer_claims)


def test_every_source_belongs_to_applicable_documents():
    response = _answer(
        "2859 Kennedy Blvd, Jersey City, NJ",
        "What is the maximum building height?",
    )
    allowed = set(response.audit_metadata.applicable_document_ids)
    assert {source.document_id for source in response.supporting_sources} <= allowed


def test_unknown_rule_returns_unknown_not_guess():
    response = _answer(
        "127-129 Warner Ave, Jersey City, NJ",
        "What is the maximum quantum flux in gigawatts?",
    )
    assert not response.answer_claims
    assert response.answer_status.value in {
        "insufficient_evidence", "partially_answered", "unsupported_question"
    }
    assert "55" not in response.answer


def test_adversarial_decoy_chunk_fails_closed():
    with pytest.raises(RetrievalScopeViolation, match="out-of-scope"):
        validate_retrieved_chunks(
            [
                {
                    "chunk_id": "decoy",
                    "document_id": "jackson_hill_rdp",
                    "text": "Maximum height is a very tempting decoy.",
                }
            ],
            allowed_document_ids={"journal_square_2060_rdp"},
        )


def test_chunk_without_document_id_fails_closed():
    with pytest.raises(RetrievalScopeViolation, match="canonical document_id"):
        validate_retrieved_chunks(
            [{"chunk_id": "legacy", "text": "Unattributed legacy text"}],
            allowed_document_ids={"jersey_city_ldo"},
        )


def test_fabricated_final_source_fails_closed():
    source = UnifiedSupportingSource(
        citation_number=1,
        document_id="journal_square_2060_rdp",
        document_title="Journal Square",
        document_type="redevelopment_plan",
        display_locator="p. 1",
        source_indexes=["invented"],
    )
    claim = AnswerClaim(
        claim_id="claim",
        topic="height",
        text="A fabricated answer",
        citation_numbers=[1],
        source_indexes=["invented"],
    )
    with pytest.raises(RetrievalScopeViolation, match="not bound"):
        validate_answer_evidence(
            sources=[source],
            claims=[claim],
            retrieved_chunks=[],
            allowed_document_ids={"journal_square_2060_rdp"},
        )
