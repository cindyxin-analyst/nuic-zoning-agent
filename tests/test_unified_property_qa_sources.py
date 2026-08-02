from __future__ import annotations

from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode


def test_html_sources_do_not_fabricate_page_numbers():
    response = answer_property_question(
        address="285 Liberty Ave, Jersey City, NJ",
        question="What can I build here?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )
    html_sources = [source for source in response.supporting_sources if source.document_id == "jersey_city_ldo"]

    assert html_sources
    assert all(source.page_number is None for source in html_sources)
    assert all(source.source_anchor for source in html_sources)
    assert all("PDF page" not in source.display_locator for source in html_sources)


def test_pdf_sources_keep_real_page_locator_and_are_deduplicated():
    response = answer_property_question(
        address="2859 Kennedy Blvd, Jersey City, NJ",
        question="What is the maximum building height?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=4,
    )
    keys = {(source.document_id, source.section_id, source.page_number, source.source_anchor) for source in response.supporting_sources}

    assert len(keys) == len(response.supporting_sources)
    assert all(source.page_number is not None for source in response.supporting_sources)
    assert all("PDF page" in source.display_locator for source in response.supporting_sources)


def test_source_documents_are_limited_to_applicable_documents():
    response = answer_property_question(
        address="285 Liberty Ave, Jersey City, NJ",
        question="What can I build here?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )
    applicable = set(response.audit_metadata.applicable_document_ids)

    assert {source.document_id for source in response.supporting_sources} <= applicable
    assert "jersey_city_zoning_map" not in {source.document_id for source in response.supporting_sources}
