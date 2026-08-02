from __future__ import annotations

import json
import sqlite3

import pytest

from scripts.audit_zoning_index_document_ids import audit_index
from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode
from src.semantic_support import SemanticSupportMismatch, validate_structured_rule_support
from src.zoning_retrieval import search_chunks


def _index(path, chunks):
    connection = sqlite3.connect(path)
    connection.execute("CREATE VIRTUAL TABLE zoning_chunks USING fts5(metadata_json UNINDEXED)")
    connection.executemany("INSERT INTO zoning_chunks(metadata_json) VALUES (?)", [(json.dumps(item),) for item in chunks])
    connection.commit()
    connection.close()


def test_index_audit_detects_missing_document_id(tmp_path):
    path = tmp_path / "index.sqlite3"
    _index(path, [{"chunk_id": "a", "section_id": "s", "page": 1}])
    report = audit_index(path)
    assert not report["audit_passed"]
    assert report["chunks_missing_document_id"] == 1


def test_index_audit_detects_unknown_document_id(tmp_path):
    path = tmp_path / "index.sqlite3"
    _index(path, [{"chunk_id": "a", "document_id": "invented", "section_id": "s", "page": 1}])
    assert audit_index(path)["unknown_document_ids"] == ["invented"]


def test_index_audit_detects_duplicate_chunk_id(tmp_path):
    path = tmp_path / "index.sqlite3"
    _index(path, [{"chunk_id": "a", "document_id": "jersey_city_ldo"}, {"chunk_id": "a", "document_id": "jersey_city_ldo"}])
    assert audit_index(path)["duplicate_chunk_ids"] == ["a"]


def test_finding_value_matches_source_extracted_value():
    chunk = {"chunk_id": "c", "document_id": "doc", "section_id": "height", "page": 12}
    rule = {"source_index": "c", "document_id": "doc", "section_id": "height", "page_number": 12, "topic": "height", "value": 55, "unit": "ft"}
    validate_structured_rule_support(finding_topic="height", finding_value=55, finding_unit="ft", source_rule=rule, source_chunk=chunk)
    with pytest.raises(SemanticSupportMismatch):
        validate_structured_rule_support(finding_topic="height", finding_value=65, finding_unit="ft", source_rule=rule, source_chunk=chunk)


def test_finding_page_and_section_come_from_chunk_metadata():
    chunk = {"chunk_id": "c", "document_id": "doc", "section_id": "height", "page": 12}
    rule = {"source_index": "c", "document_id": "doc", "section_id": "height", "page_number": 99, "topic": "height", "value": 55}
    with pytest.raises(SemanticSupportMismatch, match="page"):
        validate_structured_rule_support(finding_topic="height", finding_value=55, finding_unit=None, source_rule=rule, source_chunk=chunk)


def test_source_index_cannot_be_reused_for_unsupported_topic():
    chunk = {"chunk_id": "c", "document_id": "doc", "section_id": "parking", "page": 1}
    rule = {"source_index": "c", "document_id": "doc", "section_id": "parking", "page_number": 1, "topic": "parking", "value": 1}
    with pytest.raises(SemanticSupportMismatch, match="unrelated topic"):
        validate_structured_rule_support(finding_topic="height", finding_value=1, finding_unit=None, source_rule=rule, source_chunk=chunk)


def test_sequential_property_requests_do_not_leak_scope():
    cases = [
        ("127-129 Warner Ave, Jersey City, NJ", "jackson_hill_rdp"),
        ("2859 Kennedy Blvd, Jersey City, NJ", "journal_square_2060_rdp"),
        ("285 Liberty Ave, Jersey City, NJ", "jersey_city_ldo"),
        ("127-129 Warner Ave, Jersey City, NJ", "jackson_hill_rdp"),
    ]
    results = []
    for address, expected in cases:
        response = answer_property_question(address=address, question="What is the maximum height?", resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE)
        final = {item.document_id for item in response.supporting_sources}
        assert expected in response.audit_metadata.applicable_document_ids
        assert final <= set(response.audit_metadata.applicable_document_ids)
        results.append((response.audit_metadata.applicable_document_ids, final))
    assert results[0] == results[-1]


def test_r1_does_not_use_r3_ldo_section():
    response = answer_property_question(address="285 Liberty Ave, Jersey City, NJ", question="What is the maximum height?", resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE)
    assert all("S345-43" not in section for topic in response.topic_results for section in topic.section_ids)


def test_redevelopment_property_does_not_use_r1_bulk_section():
    response = answer_property_question(address="2859 Kennedy Blvd, Jersey City, NJ", question="What is the maximum height?", resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE)
    assert all("S345-41" not in section for topic in response.topic_results for section in topic.section_ids)


def test_answered_topics_always_have_final_source_backed_claim():
    response = answer_property_question(address="127-129 Warner Ave, Jersey City, NJ", question="What is the maximum lot coverage?", resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE)
    claimed = {item.topic for item in response.answer_claims}
    assert all(item.answer_status not in {"answered", "ready"} or item.topic in claimed for item in response.topic_results)
