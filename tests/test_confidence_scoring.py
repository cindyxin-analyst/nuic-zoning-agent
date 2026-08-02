from __future__ import annotations

from src.confidence import ConfidenceComponentCode, ConfidenceLevel, score_analysis_confidence
from src.validation import (
    RegulatoryAssertion,
    ReportMode,
    ValidationCode,
    ValidationIssue,
    ValidationSeverity,
)
from tests.phase12_helpers import confidence_inputs


def component(result, code):
    return next(item for item in result.components if item.code is code)


def test_missing_use_produces_exactly_90_high() -> None:
    _, validation, payload, assertions = confidence_inputs(use=False)
    result = score_analysis_confidence(validation, payload)
    assert result.internal_score == 90
    assert result.level is ConfidenceLevel.HIGH


def test_missing_use_and_parking_is_fixed_85_medium() -> None:
    _, validation, payload, assertions = confidence_inputs(use=False, parking=False)
    result = score_analysis_confidence(validation, payload)
    assert result.internal_score == 85
    assert result.level is ConfidenceLevel.MEDIUM


def test_unresolved_conflict_loses_component_and_caps_low() -> None:
    _, validation, payload, assertions = confidence_inputs()
    assertions.append(RegulatoryAssertion(field_name="max_stories", raw_value=6, source_document_id="other_doc", source_section_id="height-2", document_status="active", official=True))
    validation = validation.model_copy(deep=True, update={"conflict_fields": ["max_stories"], "report_generation_allowed": False})
    validation.issues.append(
        ValidationIssue(
            code=ValidationCode.MAX_STORIES_CONFLICT,
            severity=ValidationSeverity.CRITICAL,
            field_name="max_stories",
            message="conflict",
        )
    )
    payload = payload.model_copy(update={"report_mode": ReportMode.VALIDATION_ONLY, "report_generation_allowed": False})
    result = score_analysis_confidence(validation, payload)
    assert component(result, ConfidenceComponentCode.NO_UNRESOLVED_SOURCE_CONFLICTS).points_awarded == 0
    assert result.level is ConfidenceLevel.LOW


def test_empty_legacy_parameter_fails_closed() -> None:
    _, validation, payload, _ = confidence_inputs()
    result = score_analysis_confidence(validation, payload, regulatory_assertions=[])
    assert component(result, ConfidenceComponentCode.NO_UNRESOLVED_SOURCE_CONFLICTS).points_awarded == 0


def test_phase11_failure_caps_high_raw_score_to_low() -> None:
    _, validation, payload, assertions = confidence_inputs()
    validation = validation.model_copy(update={"report_generation_allowed": False})
    payload = payload.model_copy(update={"report_generation_allowed": False, "report_mode": ReportMode.VALIDATION_ONLY})
    result = score_analysis_confidence(validation, payload)
    assert result.raw_score == 100
    assert result.internal_score == 69
    assert result.level is ConfidenceLevel.LOW
    assert result.applied_caps


def test_nonblocking_warning_does_not_automatically_cap() -> None:
    _, validation, payload, assertions = confidence_inputs()
    validation = validation.model_copy(update={"status": "passed_with_warnings", "warning_count": 1})
    result = score_analysis_confidence(validation, payload)
    assert result.level is ConfidenceLevel.HIGH
    assert result.applied_caps == []


def test_inputs_are_not_modified() -> None:
    _, validation, payload, assertions = confidence_inputs()
    before = validation.model_dump(), payload.model_dump(), [item.model_dump() for item in assertions]
    score_analysis_confidence(validation, payload)
    assert before == (validation.model_dump(), payload.model_dump(), [item.model_dump() for item in assertions])


def test_output_is_deterministic_and_json_serializable() -> None:
    _, validation, payload, assertions = confidence_inputs()
    first = score_analysis_confidence(validation, payload)
    second = score_analysis_confidence(validation, payload)
    assert first.model_dump() == second.model_dump()
    assert first.model_dump_json()
