from __future__ import annotations

from src.calculations.unit_capacity import (
    calculate_preliminary_unit_capacity,
    estimate_units_from_zoning_calculation,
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
    ZoningCalculationResult,
)
from src.schemas.zoning_rules import ApprovalPath


def _assumptions(
    *,
    efficiency: float = 78.0,
    unit_size: float = 750.0,
    policy: UnitCountRoundingPolicy = UnitCountRoundingPolicy.FLOOR,
) -> UnitCapacityAssumptions:
    return UnitCapacityAssumptions(
        planning_efficiency_pct=efficiency,
        average_unit_size_sq_ft=unit_size,
        rounding_policy=policy,
        source=PlanningAssumptionSource.COMPANY_STANDARD,
        assumption_name="NUIC preliminary multifamily planning assumptions",
        notes=["Used for early screening only."],
    )


def _envelope(
    gross: float,
    *,
    basis: CalculationBasis = CalculationBasis.BY_RIGHT,
    path: ApprovalPath = ApprovalPath.BY_RIGHT,
) -> PreliminaryEnvelopeCalculation:
    return PreliminaryEnvelopeCalculation(
        status=CalculationStatus.CALCULATED,
        lot_area_sq_ft=10000.0,
        max_lot_coverage_pct=70.0,
        applied_max_stories=4,
        coverage_limited_footprint_sq_ft=7000.0,
        preliminary_gross_envelope_sq_ft=gross,
        calculation_basis=basis,
        approval_path=path,
        coverage_source_section_indexes=[0],
        story_limit_source_section_indexes=[1],
        formula="Phase 8 deterministic envelope formula",
        warnings=[],
    )


def main() -> None:
    """Run local deterministic Phase 9 acceptance examples."""

    example = calculate_preliminary_unit_capacity(
        envelope=_envelope(28000.0), assumptions=_assumptions()
    )
    print("Case A")
    print("Gross envelope: 28,000 SF")
    print("Efficiency assumption: 78%")
    print(f"Usable residential area: {example.estimated_usable_residential_area_sq_ft:,.0f} SF")
    print("Average planning unit size: 750 SF")
    print(f"Raw unit capacity: {example.raw_estimated_unit_capacity:.2f}")
    print(f"Preliminary planning estimate: {example.preliminary_unit_planning_estimate} units")
    print(f"Rounding policy: {example.rounding_policy.value}")
    print(example.disclaimer)

    floor_case = calculate_preliminary_unit_capacity(
        envelope=_envelope(2999.0),
        assumptions=_assumptions(efficiency=100.0, unit_size=100.0),
    )
    print(f"Case B: raw={floor_case.raw_estimated_unit_capacity:.2f}, estimate={floor_case.preliminary_unit_planning_estimate}")

    nearest = calculate_preliminary_unit_capacity(
        envelope=_envelope(2950.0),
        assumptions=_assumptions(
            efficiency=100.0,
            unit_size=100.0,
            policy=UnitCountRoundingPolicy.NEAREST_HALF_UP,
        ),
    )
    print(f"Case C: raw={nearest.raw_estimated_unit_capacity:.2f}, estimate={nearest.preliminary_unit_planning_estimate}")

    for label, basis, path in (
        ("D", CalculationBasis.CONDITIONAL_SCENARIO, ApprovalPath.CONDITIONAL),
        ("E", CalculationBasis.VARIANCE_SCENARIO, ApprovalPath.VARIANCE_DEPENDENT),
    ):
        result = calculate_preliminary_unit_capacity(
            envelope=_envelope(28000.0, basis=basis, path=path),
            assumptions=_assumptions(),
        )
        print(f"Case {label}: calculation_basis={result.calculation_basis.value}; {result.warnings[-1]}")

    unresolved = estimate_units_from_zoning_calculation(
        zoning_calculation=ZoningCalculationResult(
            status=CalculationStatus.INSUFFICIENT_INPUT,
            lot_area_sq_ft=10000.0,
            story_limit=None,
            envelope=None,
            warnings=[],
            unresolved_inputs=["max_stories"],
        ),
        assumptions=_assumptions(),
    )
    print(f"Case F: status={unresolved.status.value}, estimate={unresolved.estimate}")


if __name__ == "__main__":
    main()
