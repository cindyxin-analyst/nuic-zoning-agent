from __future__ import annotations

from src.confidence import ConfidenceComponentCode, ConfidenceScoringConfig, score_analysis_confidence
from src.validation import ValidatedRegulatoryAssertion, build_assertion_id
from tests.phase12_helpers import confidence_inputs


def _height_points(result) -> int:
    return next(item.points_awarded for item in result.components if item.code is ConfidenceComponentCode.HEIGHT_RULE_SUPPORTED)


def _with_height_fields(fields: set[str]):
    _, validation, payload, _ = confidence_inputs()
    verified = list(validation.verified_assertions)
    facts = dict(payload.verified_facts)
    verified_fields = set(validation.verified_fields)
    coverage = dict(validation.assertion_coverage_by_field)
    for field, value in (("max_stories", 5), ("max_height_ft", 55)):
        if field not in fields:
            continue
        identifier = build_assertion_id(field_name=field, canonical_value=value, source_document_id="official_doc", source_section_id=f"{field}-section", page_number=None, regulatory_scope=None, standard_kind="maximum")
        if not any(item.field_name == field for item in verified):
            verified.append(ValidatedRegulatoryAssertion(assertion_id=identifier, field_name=field, canonical_value=value, source_document_id="official_doc", source_section_id=f"{field}-section", standard_kind="maximum"))
        facts[field] = value
        verified_fields.add(field)
        coverage[field] = "complete"
    validation = validation.model_copy(update={"verified_assertions": verified, "verified_assertion_ids": [item.assertion_id for item in verified], "verified_fields": sorted(verified_fields), "assertion_coverage_by_field": coverage})
    payload = payload.model_copy(update={"verified_facts": facts})
    return validation, payload


def test_stories_only_height_requirement_can_pass() -> None:
    validation, payload = _with_height_fields({"max_stories"})
    assert _height_points(score_analysis_confidence(validation, payload, config=ConfidenceScoringConfig(required_height_fields=frozenset({"max_stories"})))) == 10


def test_height_feet_only_requirement_can_pass() -> None:
    validation, payload = _with_height_fields({"max_height_ft"})
    assert _height_points(score_analysis_confidence(validation, payload, config=ConfidenceScoringConfig(required_height_fields=frozenset({"max_height_ft"})))) == 10


def test_stories_and_height_requires_both_fields() -> None:
    validation, payload = _with_height_fields({"max_stories"})
    config = ConfidenceScoringConfig(required_height_fields=frozenset({"max_stories", "max_height_ft"}))
    assert _height_points(score_analysis_confidence(validation, payload, config=config)) == 0


def test_unknown_height_requirement_fails_closed() -> None:
    validation, payload = _with_height_fields({"max_stories"})
    validation = validation.model_copy(update={"controlling_rule_fields": {}})
    assert _height_points(score_analysis_confidence(validation, payload)) == 0


def test_height_field_without_verified_assertion_gets_zero() -> None:
    validation, payload = _with_height_fields({"max_height_ft"})
    validation = validation.model_copy(update={"verified_assertions": [item for item in validation.verified_assertions if item.field_name != "max_height_ft"]})
    config = ConfidenceScoringConfig(required_height_fields=frozenset({"max_height_ft"}))
    assert _height_points(score_analysis_confidence(validation, payload, config=config)) == 0
