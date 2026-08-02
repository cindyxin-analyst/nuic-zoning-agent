from __future__ import annotations

from src.confidence import (
    ConfidenceLevel,
    attach_confidence_to_report_payload,
    build_user_facing_confidence,
    score_analysis_confidence,
)
from tests.phase12_helpers import confidence_inputs


def test_user_facing_view_contains_no_internal_scores_or_percentage() -> None:
    _, validation, payload, assertions = confidence_inputs()
    view = build_user_facing_confidence(score_analysis_confidence(validation, payload))
    dumped = view.model_dump()
    assert "internal_score" not in dumped
    assert "raw_score" not in dumped
    assert "percentage" not in view.model_dump_json().casefold()


def test_internal_result_retains_audit_breakdown() -> None:
    _, validation, payload, assertions = confidence_inputs()
    result = score_analysis_confidence(validation, payload)
    assert result.internal_score == 100
    assert result.raw_score == 100
    assert len(result.components) == 8


def test_report_adapter_exposes_only_categorical_confidence() -> None:
    _, validation, payload, assertions = confidence_inputs(use=False, parking=False)
    result = score_analysis_confidence(validation, payload)
    annotated = attach_confidence_to_report_payload(payload, result)
    assert annotated.confidence.level is ConfidenceLevel.MEDIUM
    assert annotated.confidence.display_label == "Medium"
    assert "85" not in annotated.confidence.model_dump_json()


def test_user_explanation_does_not_claim_approval_probability() -> None:
    _, validation, payload, assertions = confidence_inputs()
    view = build_user_facing_confidence(score_analysis_confidence(validation, payload))
    text = view.model_dump_json().casefold()
    assert "probability" not in text
    assert "%" not in text
