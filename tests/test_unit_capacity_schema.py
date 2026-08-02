from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.schemas.unit_capacity import (
    PlanningAssumptionSource,
    UnitCapacityAssumptions,
    UnitCountRoundingPolicy,
)


def assumptions(**updates: object) -> UnitCapacityAssumptions:
    values: dict[str, object] = {
        "planning_efficiency_pct": 78.0,
        "average_unit_size_sq_ft": 750.0,
        "source": PlanningAssumptionSource.COMPANY_STANDARD,
        "assumption_name": "NUIC preliminary assumptions",
        "notes": ["Early screening only."],
    }
    values.update(updates)
    return UnitCapacityAssumptions(**values)


def test_valid_assumptions_default_to_floor() -> None:
    assert assumptions().rounding_policy is UnitCountRoundingPolicy.FLOOR
    assert assumptions(rounding_policy="nearest_half_up").rounding_policy is UnitCountRoundingPolicy.NEAREST_HALF_UP


@pytest.mark.parametrize(
    "field,value",
    [
        ("planning_efficiency_pct", 0.0),
        ("planning_efficiency_pct", -1.0),
        ("planning_efficiency_pct", 100.1),
        ("planning_efficiency_pct", float("nan")),
        ("planning_efficiency_pct", float("inf")),
        ("planning_efficiency_pct", True),
        ("average_unit_size_sq_ft", 0.0),
        ("average_unit_size_sq_ft", -1.0),
        ("average_unit_size_sq_ft", float("nan")),
        ("average_unit_size_sq_ft", float("inf")),
        ("average_unit_size_sq_ft", True),
        ("assumption_name", "  "),
        ("notes", ["Same note", " same   NOTE "]),
    ],
)
def test_invalid_assumptions_are_rejected(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        assumptions(**{field: value})


def test_extra_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        assumptions(allowed_units=29)
