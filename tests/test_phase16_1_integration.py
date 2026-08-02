from src.property_qa import property_context_from_known_fixture
from src.schemas.property_qa import PropertyQuestionResolutionMode
from src.property_qa import answer_property_question
from src.services.development_analysis_service import build_development_analysis
from src.validation.models import ValidationResult, ValidationStatus
from src.document_resolver import resolve_applicable_documents


def test_journal_square_qa_keeps_geospatial_numbers_unresolved():
    property_record, zoning = property_context_from_known_fixture(
        "2859 Kennedy Blvd, Jersey City, NJ"
    )
    validation = ValidationResult(
        status=ValidationStatus.PASSED_WITH_WARNINGS,
        report_generation_allowed=True,
        blocking_issue_count=0,
        warning_count=0,
    )
    result = build_development_analysis(
        address=property_record.normalized_address,
        property_record=property_record,
        zoning_record=zoning,
        validation_result=validation,
        applicable_documents=resolve_applicable_documents(
            property_record=property_record, zoning_record=zoning
        ),
    )
    summary = result.geospatial_verification
    assert summary is not None
    assert summary.status == "review_required"
    assert summary.map3_status == "unresolved"
    assert summary.map5_status == "unresolved"
    assert summary.story_band_envelope_status == "not_calculable"
    public = result.model_dump(mode="json")
    assert "control_points" not in str(public)
    assert "geometry_checksum" not in str(public)
