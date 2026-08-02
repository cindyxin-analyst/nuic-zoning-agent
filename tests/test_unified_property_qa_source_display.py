from __future__ import annotations

from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode


def test_html_sources_use_friendly_section_locator_without_page_or_local_path():
    response = answer_property_question(
        address="285 Liberty Ave, Jersey City, NJ",
        question="What can I build here?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )

    source = response.supporting_sources[0]
    assert source.document_title == "Jersey City Land Development Ordinance - Chapter 345"
    assert source.display_locator.startswith("§345-")
    assert source.page_number is None
    assert "CH345ZO" not in source.display_locator
    assert "storage/" not in response.model_dump_json()


def test_pdf_sources_use_document_title_and_real_pdf_page():
    response = answer_property_question(
        address="2859 Kennedy Blvd, Jersey City, NJ",
        question="What is the maximum building height?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=2,
    )
    source = response.supporting_sources[0]

    assert source.document_title == "Journal Square 2060 Redevelopment Plan"
    assert source.page_number is not None
    assert f"PDF page {source.page_number}" in source.display_locator
    assert source.official_source_url.startswith("https://")


def test_source_role_label_is_user_friendly():
    response = answer_property_question(
        address="14 W Hamilton Pl, Jersey City, NJ",
        question="Are there historic restrictions?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=4,
    )

    assert {source.source_role_label for source in response.supporting_sources} >= {
        "H base district rule",
        "Historic overlay requirement",
        "Historic design standard",
    }
