from src.document_resolver import resolve_applicable_documents
from src.property_qa import property_context_from_known_fixture
from src.services.development_analysis_service import build_development_analysis
from src.services.development_options_service import (
    build_development_options_from_analysis,
)
from src.validation import ValidationResult, ValidationStatus
from tests.test_phase19_1_regulatory_propagation import _build


def _options_for(address):
    property_record, zoning_record = property_context_from_known_fixture(address)
    analysis = build_development_analysis(
        address=property_record.normalized_address,
        property_record=property_record,
        zoning_record=zoning_record,
        validation_result=ValidationResult(
            status=ValidationStatus.PASSED_WITH_WARNINGS,
            report_generation_allowed=True,
            blocking_issue_count=0,
            warning_count=0,
        ),
        applicable_documents=resolve_applicable_documents(
            property_record=property_record, zoning_record=zoning_record
        ),
    )
    return analysis, build_development_options_from_analysis(
        analysis.model_dump(mode="json")
    )


def test_jackson_hill_options_stay_in_scope():
    analysis = _build()
    result = build_development_options_from_analysis(
        analysis.model_dump(mode="json")
    )
    assert result.upside.status.value == "unsupported_not_recommended"
    assert {
        ref.document_id for ref in result.source_refs
    } <= {"jackson_hill_rdp"}


def test_journal_square_returns_three_scoped_options():
    _, result = _options_for("2859 Kennedy Blvd, Jersey City, NJ")
    assert all((result.conservative, result.maximum_by_right, result.upside))
    assert {
        ref.document_id for ref in result.source_refs
    } <= {"journal_square_2060_rdp"}
    assert result.maximum_by_right.status.value != "by_right"


def test_r1_returns_three_options_without_redevelopment_sources():
    _, result = _options_for("285 Liberty Ave, Jersey City, NJ")
    assert all((result.conservative, result.maximum_by_right, result.upside))
    assert result.conservative.story_range[1] <= result.maximum_by_right.story_range[1]
    assert all(
        "rdp" not in ref.document_id.casefold() for ref in result.source_refs
    )
