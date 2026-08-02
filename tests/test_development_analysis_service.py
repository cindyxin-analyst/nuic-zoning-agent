from src.document_resolver import resolve_applicable_documents
from src.schemas.property import PropertyRecord, ZoningRecord
from src.services.development_analysis_service import build_development_analysis
from src.validation.models import (
    ValidatedRegulatoryAssertion,
    ValidationResult,
    ValidationStatus,
)


def _validation(*assertions, lot_verified=True):
    fields = [item.field_name for item in assertions]
    return ValidationResult(
        status=ValidationStatus.PASSED_WITH_WARNINGS,
        report_generation_allowed=True,
        blocking_issue_count=0,
        warning_count=0,
        verified_fields=["parcel", *(["lot_area_sqft"] if lot_verified else []), *fields],
        verified_assertions=list(assertions),
        verified_assertion_ids=[item.assertion_id for item in assertions],
    )


def _assertion(field, value, suffix):
    return ValidatedRegulatoryAssertion(
        assertion_id=f"a-{suffix}",
        field_name=field,
        canonical_value=value,
        source_document_id="jersey_city_ldo",
        source_section_id=f"345-{suffix}",
    )


def test_verified_inputs_are_calculated_by_phase8_and_sources_are_deduplicated():
    property_record = PropertyRecord(
        normalized_address="1 Test St, Jersey City, NJ",
        block="1",
        lot="2",
        lot_area_sqft=5000,
        source_name="verified fixture",
    )
    zoning = ZoningRecord(base_zone="R-1")
    validation = _validation(
        _assertion("max_lot_coverage_pct", 60.0, "40"),
        _assertion("max_stories", 3, "41"),
        _assertion("permitted_uses", ["One-family dwelling"], "42"),
    )
    analysis = build_development_analysis(
        address="1 Test St",
        property_record=property_record,
        zoning_record=zoning,
        validation_result=validation,
        applicable_documents=resolve_applicable_documents(
            property_record=property_record, zoning_record=zoning
        ),
    )
    assert analysis.calculations["maximum_footprint"].value == 3000
    assert analysis.calculations["gross_envelope"].value == 9000
    assert analysis.potential_development[0].status == "permitted"
    assert analysis.sources
    assert "final zoning determination" in analysis.disclaimer


def test_unverified_lot_area_fails_closed_without_numbers():
    property_record = PropertyRecord(
        normalized_address="1 Test St, Jersey City, NJ",
        lot_area_sqft=5000,
        source_name="unverified fixture",
    )
    zoning = ZoningRecord(base_zone="R-1")
    validation = _validation(
        _assertion("max_lot_coverage_pct", 60.0, "40"),
        _assertion("max_stories", 3, "41"),
        lot_verified=False,
    )
    analysis = build_development_analysis(
        address="1 Test St",
        property_record=property_record,
        zoning_record=zoning,
        validation_result=validation,
    )
    assert analysis.property_summary["lot_area_sqft"] is None
    assert analysis.calculations["maximum_footprint"].value is None
    assert analysis.calculations["maximum_footprint"].status == "not_calculable"
    assert "Verified lot area" in analysis.missing_information
