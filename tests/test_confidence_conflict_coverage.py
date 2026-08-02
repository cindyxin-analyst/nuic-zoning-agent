from __future__ import annotations

from src.confidence import (
    ConfidenceComponentCode,
    ConfidenceProfile,
    ConfidenceScoringConfig,
    score_analysis_confidence,
)
from tests.phase12_helpers import confidence_inputs


def _points(result) -> int:
    return next(item.points_awarded for item in result.components if item.code is ConfidenceComponentCode.NO_UNRESOLVED_SOURCE_CONFLICTS)


def test_use_conflict_removes_no_conflict_points() -> None:
    _, validation, payload, _ = confidence_inputs()
    validation = validation.model_copy(update={"conflict_fields": ["permitted_uses"]})
    assert _points(score_analysis_confidence(validation, payload)) == 0


def test_parking_conflict_removes_no_conflict_points() -> None:
    _, validation, payload, _ = confidence_inputs()
    validation = validation.model_copy(update={"conflict_fields": ["parking_rules"]})
    assert _points(score_analysis_confidence(validation, payload)) == 0


def test_missing_use_assertion_coverage_removes_no_conflict_points_when_required() -> None:
    _, validation, payload, _ = confidence_inputs(use=False)
    result = score_analysis_confidence(validation, payload, confidence_profile=ConfidenceProfile.FULL_ZONING_FEASIBILITY)
    assert _points(result) == 0


def test_missing_parking_assertion_coverage_removes_no_conflict_points_when_required() -> None:
    _, validation, payload, _ = confidence_inputs(parking=False)
    config = ConfidenceScoringConfig(parking_is_critical=True)
    assert _points(score_analysis_confidence(validation, payload, config=config)) == 0


def test_empty_assertion_list_does_not_count_as_no_conflicts() -> None:
    _, validation, payload, _ = confidence_inputs()
    validation = validation.model_copy(update={"verified_assertions": [], "verified_assertion_ids": []})
    assert _points(score_analysis_confidence(validation, payload)) == 0


def test_complete_scored_field_coverage_and_no_conflicts_awards_five_points() -> None:
    _, validation, payload, _ = confidence_inputs()
    assert _points(score_analysis_confidence(validation, payload)) == 5
