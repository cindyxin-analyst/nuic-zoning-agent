from __future__ import annotations

from src.confidence import ConfidenceComponentCode, score_analysis_confidence
from src.validation import RegulatoryAssertion, build_assertion_id
from tests.phase12_helpers import confidence_inputs


def _points(result, code):
    return next(item.points_awarded for item in result.components if item.code is code)


def _forged(field: str, value, *, document: str = "forged", section: str = "fake") -> RegulatoryAssertion:
    return RegulatoryAssertion(field_name=field, raw_value=value, source_document_id=document, source_section_id=section, document_status="active", is_official=True)


def test_unvalidated_external_assertion_cannot_award_use_points() -> None:
    _, validation, payload, _ = confidence_inputs(use=False, parking=False)
    result = score_analysis_confidence(validation, payload, regulatory_assertions=[_forged("permitted_uses", ["Residential"])])
    assert _points(result, ConfidenceComponentCode.USE_RULE_SUPPORTED) == 0
    assert "ignored" in " ".join(result.limitations).casefold()


def test_unvalidated_external_assertion_cannot_award_parking_points() -> None:
    _, validation, payload, _ = confidence_inputs(use=False, parking=False)
    result = score_analysis_confidence(validation, payload, regulatory_assertions=[_forged("parking_exemption", "No parking required")])
    assert _points(result, ConfidenceComponentCode.PARKING_RULE_SUPPORTED) == 0


def test_assertion_document_must_match_phase11_verified_assertion() -> None:
    _, validation, payload, assertions = confidence_inputs()
    use = next(item for item in assertions if item.field_name == "permitted_uses")
    changed = use.model_copy(update={"source_document_id": "other-document"})
    result = score_analysis_confidence(validation, payload, regulatory_assertions=[changed])
    assert _points(result, ConfidenceComponentCode.USE_RULE_SUPPORTED) == 0


def test_assertion_locator_must_match_phase11_verified_assertion() -> None:
    _, validation, payload, assertions = confidence_inputs()
    parking = next(item for item in assertions if item.field_name == "parking_rules")
    changed = parking.model_copy(update={"source_section_id": "other-section"})
    result = score_analysis_confidence(validation, payload, regulatory_assertions=[changed])
    assert _points(result, ConfidenceComponentCode.PARKING_RULE_SUPPORTED) == 0


def test_phase11_verified_use_assertion_awards_points_without_legacy_input() -> None:
    _, validation, payload, _ = confidence_inputs()
    result = score_analysis_confidence(validation, payload)
    assert _points(result, ConfidenceComponentCode.USE_RULE_SUPPORTED) == 10


def test_phase11_verified_parking_assertion_awards_points_without_legacy_input() -> None:
    _, validation, payload, _ = confidence_inputs()
    result = score_analysis_confidence(validation, payload)
    assert _points(result, ConfidenceComponentCode.PARKING_RULE_SUPPORTED) == 5


def test_assertion_id_is_deterministic() -> None:
    values = dict(field_name="max_stories", canonical_value=5, source_document_id="doc", source_section_id="s1", page_number=4, regulatory_scope="R-1", standard_kind="maximum")
    assert build_assertion_id(**values) == build_assertion_id(**values)


def test_assertion_id_changes_when_document_changes() -> None:
    values = dict(field_name="max_stories", canonical_value=5, source_section_id="s1", page_number=4, regulatory_scope="R-1", standard_kind="maximum")
    assert build_assertion_id(source_document_id="a", **values) != build_assertion_id(source_document_id="b", **values)


def test_external_assertion_does_not_mutate_validation_result() -> None:
    _, validation, payload, _ = confidence_inputs()
    before = validation.model_dump(mode="python")
    score_analysis_confidence(validation, payload, regulatory_assertions=[_forged("parking_rules", "none")])
    assert validation.model_dump(mode="python") == before


def test_verified_assertion_ids_are_serializable_and_stable() -> None:
    _, validation, _, _ = confidence_inputs()
    assert validation.verified_assertion_ids
    assert validation.model_dump_json()
    assert validation.verified_assertion_ids == [item.assertion_id for item in validation.verified_assertions]
