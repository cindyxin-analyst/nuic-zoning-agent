from __future__ import annotations

import math
import re
from collections.abc import Sequence
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP

from src.schemas.unit_capacity import (
    PreliminaryUnitCapacityEstimate,
    UnitCapacityAssumptions,
    UnitCapacityCalculationResult,
    UnitCapacityStatus,
    UnitCountRoundingPolicy,
)
from src.schemas.zoning_calculation import (
    CalculationBasis,
    CalculationStatus,
    PreliminaryEnvelopeCalculation,
    ZoningCalculationResult,
)
from src.schemas.zoning_rules import ApprovalPath


PRELIMINARY_UNIT_CAPACITY_DISCLAIMER = (
    "Preliminary planning estimate only. This result is not a zoning "
    "entitlement, approved unit count, architectural unit yield, or guaranteed "
    "development capacity. Final unit count depends on applicable density "
    "rules, unit mix, building core, stairs, elevators, circulation, mechanical "
    "space, amenity space, parking, setbacks, building code, architectural "
    "layout, affordable-housing requirements, and required approvals."
)

FORMULA = (
    "usable_area_sq_ft = preliminary_gross_envelope_sq_ft × "
    "planning_efficiency_pct ÷ 100; raw_unit_capacity = usable_area_sq_ft ÷ "
    "average_unit_size_sq_ft; whole_unit_estimate = apply configured rounding "
    "policy to raw_unit_capacity."
)


class UnitCapacityCalculationError(ValueError):
    """Raised when a supplied envelope cannot support a unit estimate."""


def _deduplicate_messages(messages: Sequence[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for message in messages:
        normalized = re.sub(r"\s+", " ", message).strip().casefold()
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(message)
    return result


def _validate_gross_envelope(value: object) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise UnitCapacityCalculationError(
            "preliminary_gross_envelope_sq_ft must be a finite positive number; "
            f"received {value!r}."
        )
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise UnitCapacityCalculationError(
            "preliminary_gross_envelope_sq_ft must be greater than 0 and finite; "
            f"received {value!r}."
        )
    return Decimal(str(value))


def _scenario_warning(basis: CalculationBasis) -> str:
    return {
        CalculationBasis.BY_RIGHT: (
            "A by-right envelope does not establish a by-right unit count."
        ),
        CalculationBasis.CONDITIONAL_SCENARIO: (
            "The envelope and unit estimate depend on a conditional approval "
            "path and must not be represented as a by-right entitlement."
        ),
        CalculationBasis.BONUS_SCENARIO: (
            "The estimate assumes satisfaction of the applicable bonus or "
            "incentive requirements. It is not available unless those requirements are met."
        ),
        CalculationBasis.VARIANCE_SCENARIO: (
            "The estimate is based on a variance-dependent envelope and must "
            "not be represented as a by-right development capacity."
        ),
        CalculationBasis.UNKNOWN: "The envelope calculation basis is unresolved.",
    }[basis]


def _basis_matches_approval_path(
    basis: CalculationBasis, path: ApprovalPath | None
) -> bool:
    return {
        CalculationBasis.BY_RIGHT: ApprovalPath.BY_RIGHT,
        CalculationBasis.CONDITIONAL_SCENARIO: ApprovalPath.CONDITIONAL,
        CalculationBasis.BONUS_SCENARIO: ApprovalPath.BONUS_BASED,
        CalculationBasis.VARIANCE_SCENARIO: ApprovalPath.VARIANCE_DEPENDENT,
    }.get(basis) is path


def _mandatory_warnings(basis: CalculationBasis) -> list[str]:
    return [
        "The estimate uses planning assumptions rather than a final architectural layout.",
        "The planning efficiency percentage is a company or project assumption, not an independently verified zoning entitlement.",
        "The average unit size is a planning assumption and does not establish an approved unit mix or compliance with minimum unit-size requirements.",
        "The result does not account for all density, parking, affordable-housing, building-code, accessibility, design, circulation, mechanical, or approval requirements.",
        "The estimate does not calculate required affordable-housing units.",
        "The estimate has not been reconciled with any separate density-based dwelling-unit limit, including units per acre, maximum dwelling units, lot area per dwelling unit, or bedroom-density limits, unless independently structured and calculated.",
        _scenario_warning(basis),
    ]


def calculate_preliminary_unit_capacity(
    *,
    envelope: PreliminaryEnvelopeCalculation,
    assumptions: UnitCapacityAssumptions,
    inherited_warnings: Sequence[str] = (),
) -> PreliminaryUnitCapacityEstimate:
    """Calculate an assumption-based unit planning estimate from Phase 8."""

    if envelope.status is not CalculationStatus.CALCULATED:
        raise UnitCapacityCalculationError(
            f"envelope status must be calculated; received {envelope.status.value!r}."
        )
    if (
        envelope.calculation_basis is CalculationBasis.UNKNOWN
        or envelope.approval_path is ApprovalPath.UNKNOWN
        or not _basis_matches_approval_path(
            envelope.calculation_basis, envelope.approval_path
        )
    ):
        raise UnitCapacityCalculationError(
            "envelope calculation_basis and approval_path must be resolved; "
            f"received {envelope.calculation_basis.value!r} and {envelope.approval_path!r}."
        )
    gross = _validate_gross_envelope(envelope.preliminary_gross_envelope_sq_ft)
    efficiency = Decimal(str(assumptions.planning_efficiency_pct))
    unit_size = Decimal(str(assumptions.average_unit_size_sq_ft))
    usable_area = gross * efficiency / Decimal("100")
    raw_units = usable_area / unit_size
    rounding = (
        ROUND_FLOOR
        if assumptions.rounding_policy is UnitCountRoundingPolicy.FLOOR
        else ROUND_HALF_UP
    )
    whole_units = int(raw_units.quantize(Decimal("1"), rounding=rounding))
    warnings = _deduplicate_messages(
        [*inherited_warnings, *envelope.warnings, *_mandatory_warnings(envelope.calculation_basis)]
    )
    if raw_units < 1:
        warnings.append(
            "The current assumptions produce less than one whole planning unit."
        )
    source_indexes = list(
        dict.fromkeys(
            [
                *envelope.coverage_source_section_indexes,
                *envelope.story_limit_source_section_indexes,
            ]
        )
    )
    return PreliminaryUnitCapacityEstimate(
        status=UnitCapacityStatus.CALCULATED,
        preliminary_gross_envelope_sq_ft=float(gross),
        planning_efficiency_pct=assumptions.planning_efficiency_pct,
        estimated_usable_residential_area_sq_ft=float(
            usable_area.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        ),
        average_unit_size_sq_ft=assumptions.average_unit_size_sq_ft,
        raw_estimated_unit_capacity=float(
            raw_units.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        ),
        preliminary_unit_planning_estimate=whole_units,
        rounding_policy=assumptions.rounding_policy,
        calculation_basis=envelope.calculation_basis,
        approval_path=envelope.approval_path,
        assumption_source=assumptions.source,
        assumption_name=assumptions.assumption_name,
        assumption_notes=list(assumptions.notes),
        envelope_source_section_indexes=source_indexes,
        formula=FORMULA,
        warnings=warnings,
        disclaimer=PRELIMINARY_UNIT_CAPACITY_DISCLAIMER,
    )


def estimate_units_from_zoning_calculation(
    *,
    zoning_calculation: ZoningCalculationResult,
    assumptions: UnitCapacityAssumptions,
) -> UnitCapacityCalculationResult:
    """Adapt a resolved Phase 8 result into a Phase 9 planning estimate."""

    envelope = zoning_calculation.envelope
    if (
        zoning_calculation.status is not CalculationStatus.CALCULATED
        or envelope is None
        or envelope.status is not CalculationStatus.CALCULATED
        or envelope.calculation_basis is CalculationBasis.UNKNOWN
        or envelope.approval_path is ApprovalPath.UNKNOWN
        or not _basis_matches_approval_path(
            envelope.calculation_basis, envelope.approval_path
        )
    ):
        warning = (
            "A preliminary unit estimate cannot be calculated because the zoning "
            "envelope calculation is unresolved."
        )
        return UnitCapacityCalculationResult(
            status=UnitCapacityStatus.UNRESOLVED_ENVELOPE,
            estimate=None,
            unresolved_inputs=["preliminary_gross_envelope_sq_ft"],
            warnings=_deduplicate_messages([*zoning_calculation.warnings, warning]),
        )
    try:
        estimate = calculate_preliminary_unit_capacity(
            envelope=envelope,
            assumptions=assumptions,
            inherited_warnings=zoning_calculation.warnings,
        )
    except UnitCapacityCalculationError as exc:
        return UnitCapacityCalculationResult(
            status=UnitCapacityStatus.INVALID_INPUT,
            estimate=None,
            unresolved_inputs=["preliminary_gross_envelope_sq_ft"],
            warnings=_deduplicate_messages([*zoning_calculation.warnings, str(exc)]),
        )
    return UnitCapacityCalculationResult(
        status=UnitCapacityStatus.CALCULATED,
        estimate=estimate,
        unresolved_inputs=[],
        warnings=estimate.warnings,
    )
