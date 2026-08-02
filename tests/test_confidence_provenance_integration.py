from __future__ import annotations

from src.confidence import ConfidenceComponentCode, score_analysis_confidence
from src.validation import RegulatoryAssertion, build_validated_report_payload, validate_zoning_analysis
from tests.phase11_helpers import valid_context


def _points(result, code):
    return next(item.points_awarded for item in result.components if item.code is code)


def _phase10_with_verified_use():
    context = valid_context()
    assertions = [
        RegulatoryAssertion(field_name="max_stories", raw_value=5, source_document_id="official_doc", source_section_id="height", document_status="active"),
        RegulatoryAssertion(field_name="max_lot_coverage_pct", raw_value=70, source_document_id="official_doc", source_section_id="coverage", document_status="active"),
        RegulatoryAssertion(field_name="permitted_uses", raw_value=["Residential"], source_document_id="official_doc", source_section_id="uses", document_status="active"),
    ]
    phase10 = context.model_dump(mode="python")
    phase10["per_source_assertions"] = [item.model_dump(mode="python") for item in assertions]
    phase10.pop("regulatory_assertions", None)
    validation = validate_zoning_analysis(phase10)
    payload = build_validated_report_payload(phase10, validation)
    return validation, payload, assertions


def test_phase10_to_phase11_to_phase12_uses_only_verified_assertions() -> None:
    validation, payload, assertions = _phase10_with_verified_use()
    forged = RegulatoryAssertion(field_name="parking_exemption", raw_value="No parking required", source_document_id="official_doc", source_section_id="forged", is_official=True, document_status="active")
    result = score_analysis_confidence(validation, payload, regulatory_assertions=[*assertions, forged])
    assert _points(result, ConfidenceComponentCode.USE_RULE_SUPPORTED) == 10
    assert _points(result, ConfidenceComponentCode.PARKING_RULE_SUPPORTED) == 0


def test_legacy_regulatory_assertions_parameter_is_fail_closed() -> None:
    validation, payload, _ = _phase10_with_verified_use()
    forged = RegulatoryAssertion(field_name="parking_rules", raw_value="Exempt", source_document_id="unknown", source_section_id="x", is_official=True)
    result = score_analysis_confidence(validation, payload, regulatory_assertions=[forged])
    assert _points(result, ConfidenceComponentCode.PARKING_RULE_SUPPORTED) == 0
    assert all(item.metadata["unverified_external_assertions_ignored"] == 1 for item in result.components)


def test_confidence_output_is_deterministic_after_provenance_filtering() -> None:
    validation, payload, assertions = _phase10_with_verified_use()
    first = score_analysis_confidence(validation, payload, regulatory_assertions=assertions)
    second = score_analysis_confidence(validation, payload, regulatory_assertions=assertions)
    assert first.model_dump() == second.model_dump()


def test_json_serialization_with_verified_assertions() -> None:
    validation, payload, _ = _phase10_with_verified_use()
    assert validation.verified_assertions
    assert score_analysis_confidence(validation, payload).model_dump_json()
