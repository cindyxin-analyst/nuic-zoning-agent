from __future__ import annotations

from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode


def test_r3_stories_question_uses_r3_scope_not_r1():
    response = answer_property_question(
        address="158 Glenwood Ave, Jersey City, NJ",
        question="How many stories are allowed?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=5,
    )
    section_ids = {
        section_id
        for topic in response.topic_results
        for section_id in topic.section_ids
    }

    assert any("S345-43" in section_id for section_id in section_ids)
    assert not any("S345-41" in section_id for section_id in section_ids)


def test_jackson_hill_uses_question_automatically_selects_rdp():
    response = answer_property_question(
        address="127-129 Warner Ave, Jersey City, NJ",
        question="What uses are permitted?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )

    assert response.audit_metadata.applicable_document_ids[0] == "jackson_hill_rdp"
    assert {source.document_id for source in response.supporting_sources} == {"jackson_hill_rdp"}
    assert not any(topic.topic == "procedures" for topic in response.topic_results)


def test_journal_square_height_question_uses_zone3_sections():
    response = answer_property_question(
        address="2859 Kennedy Blvd, Jersey City, NJ",
        question="What is the maximum building height?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )
    assert response.audit_metadata.applicable_document_ids[0] == "journal_square_2060_rdp"
    assert response.supporting_sources
    assert all(source.document_id == "journal_square_2060_rdp" for source in response.supporting_sources)
    assert any("512d91fa8c4e471a" in source.section_id for source in response.supporting_sources if source.section_id)
