from __future__ import annotations

from collections.abc import Mapping

from src.confidence.models import ConfidenceComponentCode, ConfidenceLevel, ConfidenceProfile


class InvalidConfidenceConfigurationError(ValueError):
    """Raised when confidence weights are incomplete, invalid, or do not total 100."""


DEFAULT_CONFIDENCE_WEIGHTS: dict[ConfidenceComponentCode, int] = {
    ConfidenceComponentCode.PARCEL_MATCH: 20,
    ConfidenceComponentCode.ZONING_MATCH: 20,
    ConfidenceComponentCode.PRIMARY_OFFICIAL_DOCUMENT: 20,
    ConfidenceComponentCode.HEIGHT_RULE_SUPPORTED: 10,
    ConfidenceComponentCode.COVERAGE_RULE_SUPPORTED: 10,
    ConfidenceComponentCode.USE_RULE_SUPPORTED: 10,
    ConfidenceComponentCode.PARKING_RULE_SUPPORTED: 5,
    ConfidenceComponentCode.NO_UNRESOLVED_SOURCE_CONFLICTS: 5,
}

HIGH_CONFIDENCE_MIN_SCORE = 90
MEDIUM_CONFIDENCE_MIN_SCORE = 70

CONFIDENCE_SCOPE_LABELS = {
    ConfidenceProfile.DEVELOPMENT_ENVELOPE: "Development envelope",
    ConfidenceProfile.FULL_ZONING_FEASIBILITY: "Full zoning feasibility",
}


def confidence_scope_label(profile: ConfidenceProfile) -> str:
    """Return the stable user-facing scope label for a confidence profile."""
    return CONFIDENCE_SCOPE_LABELS[profile]


def validate_confidence_weights(
    weights: Mapping[ConfidenceComponentCode, int],
) -> dict[ConfidenceComponentCode, int]:
    """Return a stable copy of a complete integer configuration totaling 100."""
    expected = set(ConfidenceComponentCode)
    if set(weights) != expected:
        raise InvalidConfidenceConfigurationError(
            "Confidence weights must define every component exactly once."
        )
    if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in weights.values()):
        raise InvalidConfidenceConfigurationError("Confidence weights must be non-negative integers.")
    if sum(weights.values()) != 100:
        raise InvalidConfidenceConfigurationError("Confidence weights must total 100; weights are never normalized.")
    return {code: weights[code] for code in ConfidenceComponentCode}


def confidence_level_from_score(score: int) -> ConfidenceLevel:
    """Map a validated integer audit score to the fixed public confidence level."""
    if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= 100:
        raise ValueError("Confidence score must be an integer from 0 through 100.")
    if score >= HIGH_CONFIDENCE_MIN_SCORE:
        return ConfidenceLevel.HIGH
    if score >= MEDIUM_CONFIDENCE_MIN_SCORE:
        return ConfidenceLevel.MEDIUM
    return ConfidenceLevel.LOW


validate_confidence_weights(DEFAULT_CONFIDENCE_WEIGHTS)
