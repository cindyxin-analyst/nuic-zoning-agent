from __future__ import annotations

from src.confidence import (
    ConfidenceComponentCode,
    ConfidenceLevel,
    ConfidenceProfile,
    build_user_facing_confidence,
    score_analysis_confidence,
)
from tests.phase12_helpers import confidence_inputs


def _points(result, code):
    return next(item.points_awarded for item in result.components if item.code is code)


def test_envelope_profile_can_be_high_without_use_rule() -> None:
    _, validation, payload, _ = confidence_inputs(use=False)
    result = score_analysis_confidence(validation, payload)
    assert result.raw_score == 90
    assert result.level is ConfidenceLevel.HIGH
    assert result.profile is ConfidenceProfile.DEVELOPMENT_ENVELOPE


def test_full_feasibility_profile_caps_missing_use_at_medium() -> None:
    _, validation, payload, _ = confidence_inputs(use=False)
    result = score_analysis_confidence(validation, payload, confidence_profile=ConfidenceProfile.FULL_ZONING_FEASIBILITY)
    assert result.level is ConfidenceLevel.MEDIUM
    assert result.internal_score <= 89
    assert any("use rule was not verified" in reason for reason in result.applied_caps)


def test_full_feasibility_use_conflict_forces_low() -> None:
    _, validation, payload, _ = confidence_inputs()
    validation = validation.model_copy(update={"conflict_fields": ["permitted_uses"]})
    result = score_analysis_confidence(validation, payload, confidence_profile=ConfidenceProfile.FULL_ZONING_FEASIBILITY)
    assert result.level is ConfidenceLevel.LOW
    assert _points(result, ConfidenceComponentCode.NO_UNRESOLVED_SOURCE_CONFLICTS) == 0


def test_full_feasibility_verified_use_allows_high() -> None:
    _, validation, payload, _ = confidence_inputs()
    result = score_analysis_confidence(validation, payload, confidence_profile=ConfidenceProfile.FULL_ZONING_FEASIBILITY)
    assert result.level is ConfidenceLevel.HIGH
    assert result.internal_score == 100


def test_user_facing_confidence_does_not_expose_profile_score() -> None:
    _, validation, payload, _ = confidence_inputs(use=False)
    result = score_analysis_confidence(validation, payload, confidence_profile=ConfidenceProfile.FULL_ZONING_FEASIBILITY)
    dumped = build_user_facing_confidence(result).model_dump()
    assert "profile" not in dumped
    assert "raw_score" not in dumped
    assert "internal_score" not in dumped


def test_parking_missing_does_not_add_profile_cap_by_default() -> None:
    _, validation, payload, _ = confidence_inputs(parking=False)
    result = score_analysis_confidence(validation, payload, confidence_profile=ConfidenceProfile.FULL_ZONING_FEASIBILITY)
    assert result.level is ConfidenceLevel.HIGH
    assert not any("parking" in reason.casefold() for reason in result.applied_caps)
