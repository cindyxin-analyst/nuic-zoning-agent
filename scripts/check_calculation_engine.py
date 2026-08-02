from __future__ import annotations

from src.calculations.preliminary_envelope import calculate_preliminary_envelope
from src.calculations.story_limit import determine_story_limit
from src.schemas.zoning_calculation import CalculationBasis
from src.schemas.zoning_rules import ApprovalPath, StoryLimitTier


def _tier(minimum: float, maximum: float | None, stories: int, path: ApprovalPath = ApprovalPath.BY_RIGHT) -> StoryLimitTier:
    return StoryLimitTier(
        description=f"Extracted tier {minimum:g} to {maximum}",
        min_lot_area_sq_ft=minimum,
        max_lot_area_sq_ft=maximum,
        min_inclusive=True,
        max_inclusive=True,
        max_stories=stories,
        approval_path=path,
    )


def main() -> None:
    """Print deterministic Phase 8 smoke-check cases without network access."""

    tiers = [_tier(4000.0, 8999.0, 5), _tier(9000.0, 14999.0, 6), _tier(15000.0, None, 7)]
    match = determine_story_limit(6675.0, tiers)
    envelope = calculate_preliminary_envelope(6675.0, 60.0, match.max_stories or 1)
    print(f"Case A: tier={match.matched_tier_index}, stories={match.max_stories}, footprint={envelope.coverage_limited_footprint_sq_ft:g}, gross={envelope.preliminary_gross_envelope_sq_ft:g}")
    print(f"Case B: tier={determine_story_limit(9000.0, tiers).matched_tier_index}")
    print(f"Case C: status={determine_story_limit(8999.5, tiers).status.value}")
    overlap = determine_story_limit(10000.0, [_tier(9000.0, 12000.0, 6), _tier(10000.0, 15000.0, 7)])
    print(f"Case D: status={overlap.status.value}")
    variance = determine_story_limit(10000.0, [_tier(9000.0, 12000.0, 6, ApprovalPath.VARIANCE_DEPENDENT)])
    assert variance.calculation_basis is CalculationBasis.VARIANCE_SCENARIO
    print(f"Case E: basis={variance.calculation_basis.value}")


if __name__ == "__main__":
    main()
