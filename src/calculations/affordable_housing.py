from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP


@dataclass(frozen=True)
class AffordableHousingCalculation:
    total_units: int
    set_aside_rate: Decimal
    raw_affordable_units: Decimal
    onsite_affordable_units: int
    trust_fund_contribution: Decimal


def calculate_aho_obligation(
    total_units: int, set_aside_rate: float | Decimal,
    *, contribution_per_fractional_unit: Decimal = Decimal("180000"),
) -> AffordableHousingCalculation:
    """Apply the guide's deterministic nearest-tenth/fraction rule."""
    if total_units < 0:
        raise ValueError("total_units cannot be negative")
    rate = Decimal(str(set_aside_rate))
    if rate < 0 or rate > 1:
        raise ValueError("set_aside_rate must be between 0 and 1")
    raw = (Decimal(total_units) * rate).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    whole = int(raw)
    fraction = raw - whole
    if fraction < Decimal("0.5"):
        onsite = whole
        contribution = (fraction * contribution_per_fractional_unit).quantize(Decimal("0.01"))
    else:
        onsite = whole + 1
        contribution = Decimal("0.00")
    return AffordableHousingCalculation(total_units, rate, raw, onsite, contribution)
