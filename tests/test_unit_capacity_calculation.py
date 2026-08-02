from __future__ import annotations

import inspect

import pytest

from src.calculations.unit_capacity import (
    PRELIMINARY_UNIT_CAPACITY_DISCLAIMER,
    UnitCapacityCalculationError,
    calculate_preliminary_unit_capacity,
)
from src.schemas.unit_capacity import (
    PlanningAssumptionSource,
    UnitCapacityAssumptions,
    UnitCountRoundingPolicy,
)
from src.schemas.zoning_calculation import (
    CalculationBasis,
    CalculationStatus,
    PreliminaryEnvelopeCalculation,
)
from src.schemas.zoning_rules import ApprovalPath


def envelope(gross: float, *, basis: CalculationBasis = CalculationBasis.BY_RIGHT, path: ApprovalPath = ApprovalPath.BY_RIGHT) -> PreliminaryEnvelopeCalculation:
    return PreliminaryEnvelopeCalculation(status=CalculationStatus.CALCULATED, lot_area_sq_ft=10000.0, max_lot_coverage_pct=70.0, applied_max_stories=4, coverage_limited_footprint_sq_ft=7000.0, preliminary_gross_envelope_sq_ft=gross, calculation_basis=basis, approval_path=path, coverage_source_section_indexes=[2], story_limit_source_section_indexes=[1, 2], formula="phase 8", warnings=["Envelope warning."])


def assumptions(*, efficiency: float = 78.0, unit_size: float = 750.0, policy: UnitCountRoundingPolicy = UnitCountRoundingPolicy.FLOOR) -> UnitCapacityAssumptions:
    return UnitCapacityAssumptions(planning_efficiency_pct=efficiency, average_unit_size_sq_ft=unit_size, rounding_policy=policy, source=PlanningAssumptionSource.COMPANY_STANDARD, assumption_name="Base planning scenario", notes=["Screening only."])


def test_example_formula_and_provenance() -> None:
    result = calculate_preliminary_unit_capacity(envelope=envelope(28000.0), assumptions=assumptions())
    assert result.estimated_usable_residential_area_sq_ft == 21840
    assert result.raw_estimated_unit_capacity == 29.12
    assert result.preliminary_unit_planning_estimate == 29
    assert result.envelope_source_section_indexes == [2, 1]
    assert result.assumption_source is PlanningAssumptionSource.COMPANY_STANDARD


@pytest.mark.parametrize("raw,expected", [(29.01, 29), (29.50, 29), (29.99, 29)])
def test_floor_rounding(raw: float, expected: int) -> None:
    result = calculate_preliminary_unit_capacity(envelope=envelope(raw * 100.0), assumptions=assumptions(efficiency=100.0, unit_size=100.0))
    assert result.preliminary_unit_planning_estimate == expected


@pytest.mark.parametrize("raw,expected", [(29.49, 29), (29.50, 30), (29.51, 30)])
def test_nearest_half_up(raw: float, expected: int) -> None:
    result = calculate_preliminary_unit_capacity(envelope=envelope(raw * 100.0), assumptions=assumptions(efficiency=100.0, unit_size=100.0, policy=UnitCountRoundingPolicy.NEAREST_HALF_UP))
    assert result.preliminary_unit_planning_estimate == expected


def test_raw_units_use_unrounded_usable_area() -> None:
    result = calculate_preliminary_unit_capacity(envelope=envelope(100.1), assumptions=assumptions(efficiency=50.0, unit_size=10.0))
    assert result.raw_estimated_unit_capacity == 5.01


def test_less_than_one_unit_remains_zero() -> None:
    result = calculate_preliminary_unit_capacity(envelope=envelope(100.0), assumptions=assumptions(unit_size=1000.0))
    assert result.preliminary_unit_planning_estimate == 0
    assert any("less than one" in warning for warning in result.warnings)


def test_disclaimer_and_terminology() -> None:
    result = calculate_preliminary_unit_capacity(envelope=envelope(28000.0), assumptions=assumptions())
    assert result.disclaimer == PRELIMINARY_UNIT_CAPACITY_DISCLAIMER
    for text in ("Preliminary planning estimate only", "not a zoning entitlement", "Final unit count depends"):
        assert text in result.disclaimer
    assert not {"allowed_units", "approved_units", "entitled_units"} & result.model_dump().keys()


@pytest.mark.parametrize("basis,path,warning", [(CalculationBasis.BY_RIGHT, ApprovalPath.BY_RIGHT, "by-right unit count"), (CalculationBasis.CONDITIONAL_SCENARIO, ApprovalPath.CONDITIONAL, "conditional approval"), (CalculationBasis.BONUS_SCENARIO, ApprovalPath.BONUS_BASED, "bonus or incentive"), (CalculationBasis.VARIANCE_SCENARIO, ApprovalPath.VARIANCE_DEPENDENT, "variance-dependent")])
def test_calculation_basis_warnings(basis: CalculationBasis, path: ApprovalPath, warning: str) -> None:
    result = calculate_preliminary_unit_capacity(envelope=envelope(28000.0, basis=basis, path=path), assumptions=assumptions())
    assert result.calculation_basis is basis
    assert any(warning in message for message in result.warnings)


def test_unknown_basis_is_rejected() -> None:
    with pytest.raises(UnitCapacityCalculationError):
        calculate_preliminary_unit_capacity(envelope=envelope(28000.0, basis=CalculationBasis.UNKNOWN), assumptions=assumptions())


@pytest.mark.parametrize(
    "basis,path",
    [
        (CalculationBasis.BY_RIGHT, ApprovalPath.UNKNOWN),
        (CalculationBasis.UNKNOWN, ApprovalPath.BY_RIGHT),
        (CalculationBasis.BY_RIGHT, ApprovalPath.CONDITIONAL),
        (CalculationBasis.CONDITIONAL_SCENARIO, ApprovalPath.BY_RIGHT),
    ],
)
def test_unknown_or_inconsistent_basis_and_path_are_rejected(
    basis: CalculationBasis, path: ApprovalPath
) -> None:
    with pytest.raises(UnitCapacityCalculationError):
        calculate_preliminary_unit_capacity(
            envelope=envelope(28000.0, basis=basis, path=path),
            assumptions=assumptions(),
        )


def test_public_calculator_always_injects_fixed_disclaimer() -> None:
    assert "disclaimer" not in inspect.signature(
        calculate_preliminary_unit_capacity
    ).parameters
    for basis, path in (
        (CalculationBasis.BY_RIGHT, ApprovalPath.BY_RIGHT),
        (CalculationBasis.CONDITIONAL_SCENARIO, ApprovalPath.CONDITIONAL),
        (CalculationBasis.BONUS_SCENARIO, ApprovalPath.BONUS_BASED),
        (CalculationBasis.VARIANCE_SCENARIO, ApprovalPath.VARIANCE_DEPENDENT),
    ):
        result = calculate_preliminary_unit_capacity(
            envelope=envelope(28000.0, basis=basis, path=path),
            assumptions=assumptions(),
        )
        assert result.disclaimer == PRELIMINARY_UNIT_CAPACITY_DISCLAIMER
        assert result.disclaimer


def test_every_success_includes_product_boundary_warnings() -> None:
    result = calculate_preliminary_unit_capacity(
        envelope=envelope(28000.0), assumptions=assumptions()
    )
    joined = " ".join(result.warnings)
    assert "by-right unit count" in joined
    assert "density-based dwelling-unit limit" in joined
    assert "units per acre" in joined
    assert "affordable-housing units" in joined
