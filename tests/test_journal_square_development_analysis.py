from src.document_resolver import resolve_applicable_documents
from src.property_qa import property_context_from_known_fixture
from src.services.development_analysis_service import build_development_analysis
from src.validation import ValidationResult, ValidationStatus


def test_zone3_development_analysis_uses_bundle_not_empty_placeholders():
    property_record, zoning_record = property_context_from_known_fixture(
        "2859 Kennedy Blvd, Jersey City, NJ"
    )
    validation = ValidationResult(
        status=ValidationStatus.PASSED_WITH_WARNINGS,
        report_generation_allowed=True,
        blocking_issue_count=0,
        warning_count=0,
    )
    analysis = build_development_analysis(
        address=property_record.normalized_address,
        property_record=property_record,
        zoning_record=zoning_record,
        validation_result=validation,
        applicable_documents=resolve_applicable_documents(
            property_record=property_record, zoning_record=zoning_record
        ),
    )
    standards = {item.category: item for item in analysis.development_standards}
    assert analysis.analysis_status != "blocked"
    assert standards["minimum_lot_area"].value == 7500
    assert standards["minimum_lot_width"].value == 75
    assert standards["minimum_lot_depth"].value == 100
    assert standards["maximum_stories"].display_status == "verified_conditional"
    assert standards["maximum_height"].display_status == "verified_conditional"
    assert standards["maximum_lot_coverage"].display_status == "not_regulated"
    assert standards["density"].display_status == "not_regulated"
    assert standards["floor_area_ratio"].display_status == "not_regulated"
    assert standards["rear_setback"].rule_verified is True
    assert standards["parking"].page == 37
    assert analysis.potential_development[0].page == 52
    table8 = next(source for source in analysis.sources if source.table_number == "Table 8")
    table9 = next(source for source in analysis.sources if source.table_number == "Table 9")
    assert table8.page == 54
    assert "max_height" in table8.supports
    assert table9.page == 54
