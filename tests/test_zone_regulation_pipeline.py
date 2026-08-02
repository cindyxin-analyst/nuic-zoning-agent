from pathlib import Path

from src.document_resolver import load_registry
from src.schemas.documents import ApplicableDocument, DocumentType
from src.tiered_development_standards import select_tiered_height
from src.zone_regulation_pipeline import (
    _height_standard,
    build_zone_rule_set,
    inspect_document_index,
    retrieve_zone_regulation_bundle,
    validate_zone_topics,
)
from src.property_question_topics import PropertyQuestionTopic


def _document() -> ApplicableDocument:
    entry = load_registry()["documents"]["journal_square_2060_rdp"]
    return ApplicableDocument(
        document_id="journal_square_2060_rdp",
        document_type=DocumentType.REDEVELOPMENT_PLAN,
        title=entry["document_title"],
        applicability="Zone 3 integration snapshot",
        priority=1,
        source_role="primary_document",
        source_url=entry["download_url"],
        applicable_sections=["Zone 3 - Commercial Center"],
        classification=entry["classification"],
        currency=entry["currency"],
    )


def test_journal_square_index_is_current_and_zone_tables_are_whole():
    document = _document()
    health = inspect_document_index(document)
    assert health.status.value == "healthy"
    assert health.content_hash == health.indexed_content_hash
    assert health.page_count == 124
    assert health.chunk_count == 159
    assert health.table_count >= 16

    bundle = retrieve_zone_regulation_bundle(
        document=document, zone_name="Zone 3 - Commercial Center"
    )
    assert bundle.zone_chunks
    assert {table["title"] for table in bundle.tables} == {"Table 8", "Table 9"}
    table8 = next(table for table in bundle.tables if table["title"] == "Table 8")
    table9 = next(table for table in bundle.tables if table["title"] == "Table 9")
    assert table8["pdf_page_number"] == 54
    assert table8["page_index"] == 53
    assert len(table8["rows"]) == 11
    assert table9["pdf_page_number"] == 54
    assert len(table9["rows"]) == 7


def test_zone_rule_set_has_status_semantics_and_exact_citations():
    bundle = retrieve_zone_regulation_bundle(
        document=_document(), zone_name="Zone 3 - Commercial Center"
    )
    rules = build_zone_rule_set(bundle)
    by_topic = {}
    for finding in rules.findings:
        by_topic.setdefault(finding.topic.value, []).append(finding)
        assert finding.citations
        assert finding.citations[0].excerpt
        assert finding.citations[0].pdf_page_number

    assert by_topic["min_lot_area"][0].value == 7500
    assert by_topic["min_lot_width"][0].value == 75
    assert by_topic["min_lot_depth"][0].value == 100
    assert by_topic["density"][0].resolution_status == "not_separately_regulated"
    assert by_topic["far"][0].resolution_status == "not_separately_regulated"
    assert by_topic["lot_coverage"][0].resolution_status == "not_separately_regulated"
    assert by_topic["rear_setback"][0].resolution_status == "no_requirement"
    assert by_topic["building_stepback"][0].citations[0].table_title == "Table 9"
    assert by_topic["parking"][0].citations[0].pdf_page_number == 37


def test_all_journal_square_height_boundaries_select_deterministically():
    bundle = retrieve_zone_regulation_bundle(
        document=_document(), zone_name="Zone 3 - Commercial Center"
    )
    standard, _row = _height_standard(bundle)
    expected = {
        2499: 3,
        2500: 5,
        4999: 5,
        5000: 8,
        7499: 8,
        7500: 10,
        9999: 10,
        10000: 18,
        12499: 18,
        12500: 25,
    }
    for lot_area, stories in expected.items():
        selected = select_tiered_height(
            lot_area_sqft=lot_area,
            transit_proximity_verified=False,
            standard_table=standard,
        )
        assert selected.selected_tier.maximum_stories == stories


def test_unrelated_ldo_warning_does_not_block_verified_rdp_topics():
    bundle = retrieve_zone_regulation_bundle(
        document=_document(), zone_name="Zone 3 - Commercial Center"
    )
    validation = validate_zone_topics(
        build_zone_rule_set(bundle),
        [
            PropertyQuestionTopic.PERMITTED_USES,
            PropertyQuestionTopic.MAX_HEIGHT,
            PropertyQuestionTopic.PARKING,
        ],
        non_blocking_warnings=["Supplemental LDO version metadata remains unresolved."],
    )
    assert validation.overall_status != "blocked"
    assert validation.topic_results["permitted_uses"].accepted_findings
    assert validation.topic_results["max_height"].accepted_findings
    assert validation.topic_results["parking"].accepted_findings
