from __future__ import annotations

from src.confidence import ConfidenceComponentCode, ConfidenceLevel, score_analysis_confidence
from src.validation import RegulatoryAssertion, build_validated_report_payload, validate_zoning_analysis
from tests.phase11_helpers import copied_context, valid_context
from tests.phase12_helpers import confidence_inputs


def component(result, code: ConfidenceComponentCode):
    return next(item for item in result.components if item.code is code)


def test_full_evidence_scores_all_eight_components() -> None:
    _, validation, payload, assertions = confidence_inputs()
    result = score_analysis_confidence(validation, payload)
    assert result.raw_score == result.internal_score == 100
    assert result.level is ConfidenceLevel.HIGH
    assert all(item.points_awarded == item.weight for item in result.components)


def test_parcel_missing_scores_zero_and_caps_low() -> None:
    context = copied_context(property_record=None)
    validation = validate_zoning_analysis(context)
    result = score_analysis_confidence(validation, build_validated_report_payload(context, validation))
    assert component(result, ConfidenceComponentCode.PARCEL_MATCH).points_awarded == 0
    assert result.level is ConfidenceLevel.LOW


def test_zoning_missing_scores_zero_and_caps_low() -> None:
    context = copied_context(zoning_record={})
    validation = validate_zoning_analysis(context)
    result = score_analysis_confidence(validation, build_validated_report_payload(context, validation))
    assert component(result, ConfidenceComponentCode.ZONING_MATCH).points_awarded == 0
    assert result.level is ConfidenceLevel.LOW


def test_primary_document_missing_scores_zero() -> None:
    context = copied_context(regulatory_documents=[])
    validation = validate_zoning_analysis(context)
    result = score_analysis_confidence(validation, build_validated_report_payload(context, validation))
    assert component(result, ConfidenceComponentCode.PRIMARY_OFFICIAL_DOCUMENT).points_awarded == 0
    assert result.level is ConfidenceLevel.LOW


def test_active_document_without_date_scores_zero() -> None:
    context = valid_context()
    context.regulatory_documents[0].effective_date = None
    context.regulatory_documents[0].status = "active"
    validation = validate_zoning_analysis(context)
    result = score_analysis_confidence(validation, build_validated_report_payload(context, validation))
    assert component(result, ConfidenceComponentCode.PRIMARY_OFFICIAL_DOCUMENT).points_awarded == 0


def test_unsupported_stories_scores_zero_and_low() -> None:
    context = valid_context()
    context.zoning_rules["source_sections"] = []
    validation = validate_zoning_analysis(context)
    result = score_analysis_confidence(validation, build_validated_report_payload(context, validation))
    assert component(result, ConfidenceComponentCode.HEIGHT_RULE_SUPPORTED).points_awarded == 0
    assert result.level is ConfidenceLevel.LOW


def test_unsupported_coverage_scores_zero() -> None:
    context = valid_context()
    context.zoning_rules["source_sections"] = [{"document_id": "official_doc", "chunk_id": "height", "supports": [{"field": "max_stories"}]}]
    validation = validate_zoning_analysis(context)
    result = score_analysis_confidence(validation, build_validated_report_payload(context, validation))
    assert component(result, ConfidenceComponentCode.COVERAGE_RULE_SUPPORTED).points_awarded == 0


def test_use_and_unchecked_parking_do_not_receive_points() -> None:
    _, validation, payload, assertions = confidence_inputs(use=False, parking=False)
    result = score_analysis_confidence(validation, payload)
    assert component(result, ConfidenceComponentCode.USE_RULE_SUPPORTED).points_awarded == 0
    assert component(result, ConfidenceComponentCode.PARKING_RULE_SUPPORTED).points_awarded == 0


def test_official_parking_exemption_receives_points() -> None:
    context, _, _, assertions = confidence_inputs(parking=False)
    exemption = RegulatoryAssertion(field_name="parking_exemption", raw_value="No off-street parking is required.", source_document_id="official_doc", source_section_id="parking-exemption", document_status="active", official=True)
    context.regulatory_assertions.append(exemption)
    validation = validate_zoning_analysis(context)
    payload = build_validated_report_payload(context, validation)
    result = score_analysis_confidence(validation, payload)
    assert component(result, ConfidenceComponentCode.PARKING_RULE_SUPPORTED).points_awarded == 5
