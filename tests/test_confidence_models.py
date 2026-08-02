from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.confidence import (
    DEFAULT_CONFIDENCE_WEIGHTS,
    ConfidenceComponentCode,
    ConfidenceComponentResult,
    ConfidenceComponentStatus,
    ConfidenceLevel,
    InvalidConfidenceConfigurationError,
    confidence_level_from_score,
    validate_confidence_weights,
)


def test_default_weights_total_100() -> None:
    assert sum(DEFAULT_CONFIDENCE_WEIGHTS.values()) == 100
    assert list(DEFAULT_CONFIDENCE_WEIGHTS) == list(ConfidenceComponentCode)


@pytest.mark.parametrize("score,level", [(100, ConfidenceLevel.HIGH), (90, ConfidenceLevel.HIGH), (89, ConfidenceLevel.MEDIUM), (70, ConfidenceLevel.MEDIUM), (69, ConfidenceLevel.LOW), (0, ConfidenceLevel.LOW)])
def test_level_boundaries(score: int, level: ConfidenceLevel) -> None:
    assert confidence_level_from_score(score) is level


def test_invalid_weight_total_fails_fast() -> None:
    weights = dict(DEFAULT_CONFIDENCE_WEIGHTS)
    weights[ConfidenceComponentCode.PARKING_RULE_SUPPORTED] = 0
    with pytest.raises(InvalidConfidenceConfigurationError, match="total 100"):
        validate_confidence_weights(weights)


def test_incomplete_weight_configuration_fails_fast() -> None:
    weights = dict(DEFAULT_CONFIDENCE_WEIGHTS)
    weights.pop(ConfidenceComponentCode.PARKING_RULE_SUPPORTED)
    with pytest.raises(InvalidConfidenceConfigurationError, match="every component"):
        validate_confidence_weights(weights)


def test_points_cannot_exceed_weight() -> None:
    with pytest.raises(ValidationError, match="cannot exceed"):
        ConfidenceComponentResult(code=ConfidenceComponentCode.HEIGHT_RULE_SUPPORTED, label="Height", weight=10, points_awarded=15, status=ConfidenceComponentStatus.SATISFIED, explanation="invalid")


def test_score_must_be_integer_in_range() -> None:
    with pytest.raises(ValueError):
        confidence_level_from_score(101)
