from __future__ import annotations

import pytest

from src.calculations.preliminary_envelope import calculate_preliminary_envelope


def test_example_envelope() -> None:
    result = calculate_preliminary_envelope(6675.0, 60.0, 5)
    assert result.coverage_limited_footprint_sq_ft == 4005
    assert result.preliminary_gross_envelope_sq_ft == 20025


def test_rounds_half_up_and_uses_unrounded_intermediate() -> None:
    result = calculate_preliminary_envelope(5.0, 50.0, 3)
    assert result.coverage_limited_footprint_sq_ft == 3
    assert result.preliminary_gross_envelope_sq_ft == 8


@pytest.mark.parametrize("area,coverage,stories", [(0.0, 50.0, 1), (1.0, 0.0, 1), (1.0, 101.0, 1), (1.0, 50.0, 0), (float("nan"), 50.0, 1), (1.0, float("inf"), 1), (True, 50.0, 1)])
def test_invalid_inputs(area: object, coverage: object, stories: object) -> None:
    with pytest.raises(ValueError):
        calculate_preliminary_envelope(area, coverage, stories)
