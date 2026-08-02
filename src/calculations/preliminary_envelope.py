from __future__ import annotations

import math
from collections.abc import Sequence
from decimal import Decimal, ROUND_HALF_UP

from src.schemas.zoning_calculation import (
    CalculationBasis,
    CalculationStatus,
    PreliminaryEnvelopeCalculation,
)
from src.schemas.zoning_rules import ApprovalPath


def _positive_number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite positive number; got {value!r}.")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{label} must be a finite positive number; got {value!r}.")
    return number


def _round_sq_ft(value: Decimal) -> float:
    return float(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def calculate_preliminary_envelope(
    lot_area_sq_ft: float,
    max_lot_coverage_pct: float,
    max_stories: int,
    *,
    calculation_basis: CalculationBasis = CalculationBasis.BY_RIGHT,
    approval_path: ApprovalPath | None = ApprovalPath.BY_RIGHT,
    coverage_source_section_indexes: Sequence[int] = (),
    story_limit_source_section_indexes: Sequence[int] = (),
) -> PreliminaryEnvelopeCalculation:
    """Calculate a coverage-only footprint and gross envelope using Decimal."""

    area = _positive_number(lot_area_sq_ft, "lot_area_sq_ft")
    coverage = _positive_number(max_lot_coverage_pct, "max_lot_coverage_pct")
    if coverage > 100:
        raise ValueError(f"max_lot_coverage_pct must not exceed 100; got {max_lot_coverage_pct!r}.")
    if isinstance(max_stories, bool) or not isinstance(max_stories, int) or max_stories <= 0:
        raise ValueError(f"max_stories must be a positive integer; got {max_stories!r}.")
    footprint = Decimal(str(area)) * Decimal(str(coverage)) / Decimal("100")
    gross = footprint * Decimal(max_stories)
    warnings = [
        "This coverage-only theoretical envelope does not account for setbacks, easements, FAR, or building-code constraints."
    ]
    if calculation_basis is not CalculationBasis.BY_RIGHT:
        warnings.append(
            f"This is a {calculation_basis.value}; it is not a by-right entitlement."
        )
    return PreliminaryEnvelopeCalculation(
        status=CalculationStatus.CALCULATED,
        lot_area_sq_ft=area,
        max_lot_coverage_pct=coverage,
        applied_max_stories=max_stories,
        coverage_limited_footprint_sq_ft=_round_sq_ft(footprint),
        preliminary_gross_envelope_sq_ft=_round_sq_ft(gross),
        calculation_basis=calculation_basis,
        approval_path=approval_path,
        coverage_source_section_indexes=list(dict.fromkeys(coverage_source_section_indexes)),
        story_limit_source_section_indexes=list(dict.fromkeys(story_limit_source_section_indexes)),
        formula="lot_area_sq_ft * max_lot_coverage_pct / 100 * applied_max_stories",
        warnings=warnings,
    )
