from __future__ import annotations

from src.base_zoning_pipeline import answer_base_zoning_question, build_topic_request
from src.schemas.base_zoning import BaseZoningTopic


def test_topic_request_uses_allowed_document_and_section_scope():
    request = build_topic_request(district="R-2", topic=BaseZoningTopic.BUILDING_HEIGHT)
    assert request.document_id == "jersey_city_ldo"
    assert any("S345-42" in section for section in request.allowed_section_ids)
    assert not any("S345-41" in section for section in request.allowed_section_ids)


def test_answer_preserves_per_topic_evidence_and_district_isolation():
    answer = answer_base_zoning_question(base_zone="R-3", question="What can I build here?", top_k_per_topic=2)
    assert answer.district == "R-3"
    assert answer.topic_bundles
    height = next(bundle for bundle in answer.topic_bundles if bundle.topic is BaseZoningTopic.BUILDING_HEIGHT)
    assert any("S345-43" in section for section in height.request.allowed_section_ids)
    assert not any("S345-42" in section for section in height.request.allowed_section_ids)
    for bundle in answer.topic_bundles:
        for item in bundle.evidence:
            assert item["document_id"] == "jersey_city_ldo"
            assert item["section_id"] in bundle.request.allowed_section_ids
