from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.calculations.story_limit import determine_story_limit
from src.schemas.zoning_calculation import CalculationBasis, CalculationStatus
from src.schemas.zoning_rules import ApprovalPath, StoryLimitTier


def tier(minimum: float | None, maximum: float | None, stories: int = 5, *, min_inclusive: bool = True, max_inclusive: bool = True, path: ApprovalPath = ApprovalPath.BY_RIGHT) -> StoryLimitTier:
    return StoryLimitTier(description="Official interval", min_lot_area_sq_ft=minimum, max_lot_area_sq_ft=maximum, min_inclusive=min_inclusive, max_inclusive=max_inclusive, max_stories=stories, approval_path=path)


@pytest.mark.parametrize("minimum,maximum", [(4000.0, 8999.0), (4000.0, None), (None, 8999.0)])
def test_valid_tiers(minimum: float | None, maximum: float | None) -> None:
    assert tier(minimum, maximum).max_stories == 5


@pytest.mark.parametrize("kwargs", [
    {"min_lot_area_sq_ft": -1.0, "max_lot_area_sq_ft": 5.0},
    {"min_lot_area_sq_ft": 0.0, "max_lot_area_sq_ft": 5.0},
    {"min_lot_area_sq_ft": 6.0, "max_lot_area_sq_ft": 5.0},
    {"min_lot_area_sq_ft": 5.0, "max_lot_area_sq_ft": 5.0, "min_inclusive": False},
])
def test_invalid_tier_ranges(kwargs: dict[str, object]) -> None:
    payload = dict(description="Official", min_lot_area_sq_ft=1.0, max_lot_area_sq_ft=5.0, min_inclusive=True, max_inclusive=True, max_stories=5, approval_path=ApprovalPath.BY_RIGHT)
    payload.update(kwargs)
    with pytest.raises(ValidationError):
        StoryLimitTier(**payload)


@pytest.mark.parametrize("area,stories", [(3999.99, None), (4000.0, 5), (6675.0, 5), (8999.0, 5), (8999.5, None), (9000.0, 6), (14999.0, 6), (14999.5, None), (15000.0, 7), (50000.0, 7)])
def test_boundaries(area: float, stories: int | None) -> None:
    tiers = [tier(4000.0, 8999.0), tier(9000.0, 14999.0, 6), tier(15000.0, None, 7)]
    assert determine_story_limit(area, tiers).max_stories == stories


def test_overlap_is_ambiguous_even_when_values_agree() -> None:
    result = determine_story_limit(10000.0, [tier(9000.0, 12000.0), tier(10000.0, 14000.0)])
    assert result.status is CalculationStatus.AMBIGUOUS_RULES
    assert result.max_stories is None


def test_variance_basis_is_not_by_right() -> None:
    result = determine_story_limit(5000.0, [tier(4000.0, 6000.0, path=ApprovalPath.VARIANCE_DEPENDENT)])
    assert result.calculation_basis is CalculationBasis.VARIANCE_SCENARIO


@pytest.mark.parametrize("area", [0, -1, float("nan"), float("inf"), True])
def test_invalid_area(area: object) -> None:
    with pytest.raises(ValueError, match=repr(area)):
        determine_story_limit(area, [])


@pytest.mark.parametrize(
    "updates",
    [
        {"max_stories": True},
        {"min_lot_area_sq_ft": True},
        {"max_lot_area_sq_ft": float("nan")},
        {"max_lot_area_sq_ft": float("inf")},
    ],
)
def test_story_tier_rejects_non_strict_numeric_values(
    updates: dict[str, object],
) -> None:
    payload: dict[str, object] = {
        "description": "Official interval",
        "min_lot_area_sq_ft": 4000.0,
        "max_lot_area_sq_ft": 8999.0,
        "min_inclusive": True,
        "max_inclusive": True,
        "max_stories": 5,
        "approval_path": ApprovalPath.BY_RIGHT,
    }
    payload.update(updates)
    with pytest.raises(ValidationError):
        StoryLimitTier(**payload)
