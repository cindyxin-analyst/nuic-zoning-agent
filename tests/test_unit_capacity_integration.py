from __future__ import annotations

from src.calculations.unit_capacity import estimate_units_from_zoning_calculation
from src.schemas.unit_capacity import PlanningAssumptionSource, UnitCapacityAssumptions, UnitCapacityStatus
from src.schemas.zoning_calculation import CalculationBasis, CalculationStatus, PreliminaryEnvelopeCalculation, ZoningCalculationResult
from src.schemas.zoning_rules import ApprovalPath


def assumptions() -> UnitCapacityAssumptions:
    return UnitCapacityAssumptions(planning_efficiency_pct=78.0, average_unit_size_sq_ft=750.0, source=PlanningAssumptionSource.USER_PROVIDED, assumption_name="User scenario", notes=[])


def envelope() -> PreliminaryEnvelopeCalculation:
    return PreliminaryEnvelopeCalculation(status=CalculationStatus.CALCULATED, lot_area_sq_ft=10000.0, max_lot_coverage_pct=70.0, applied_max_stories=4, coverage_limited_footprint_sq_ft=7000.0, preliminary_gross_envelope_sq_ft=28000.0, calculation_basis=CalculationBasis.BY_RIGHT, approval_path=ApprovalPath.BY_RIGHT, coverage_source_section_indexes=[0, 0], story_limit_source_section_indexes=[1], formula="phase 8", warnings=[" Shared   warning "])


def zoning_result(value: PreliminaryEnvelopeCalculation | None) -> ZoningCalculationResult:
    return ZoningCalculationResult(status=CalculationStatus.CALCULATED if value else CalculationStatus.INSUFFICIENT_INPUT, lot_area_sq_ft=10000.0, story_limit=None, envelope=value, warnings=["shared warning", "Phase 8 warning."], unresolved_inputs=[] if value else ["max_stories"])


def test_successful_adapter_preserves_and_deduplicates_warnings() -> None:
    result = estimate_units_from_zoning_calculation(zoning_calculation=zoning_result(envelope()), assumptions=assumptions())
    assert result.status is UnitCapacityStatus.CALCULATED
    assert result.estimate is not None
    assert result.estimate.envelope_source_section_indexes == [0, 1]
    assert sum("shared warning" in warning.casefold() for warning in result.warnings) == 1


def test_missing_envelope_is_unresolved() -> None:
    result = estimate_units_from_zoning_calculation(zoning_calculation=zoning_result(None), assumptions=assumptions())
    assert result.status is UnitCapacityStatus.UNRESOLVED_ENVELOPE
    assert result.estimate is None


def test_non_calculated_envelope_is_unresolved() -> None:
    unresolved = envelope().model_copy(update={"status": CalculationStatus.NO_MATCHING_RULE})
    result = estimate_units_from_zoning_calculation(zoning_calculation=zoning_result(unresolved), assumptions=assumptions())
    assert result.status is UnitCapacityStatus.UNRESOLVED_ENVELOPE


def test_invalid_gross_envelope_returns_invalid_input() -> None:
    invalid = envelope().model_copy(update={"preliminary_gross_envelope_sq_ft": 0.0})
    result = estimate_units_from_zoning_calculation(zoning_calculation=zoning_result(invalid), assumptions=assumptions())
    assert result.status is UnitCapacityStatus.INVALID_INPUT
    assert result.estimate is None


def test_inconsistent_basis_and_path_are_unresolved() -> None:
    inconsistent = envelope().model_copy(
        update={"approval_path": ApprovalPath.CONDITIONAL}
    )
    result = estimate_units_from_zoning_calculation(
        zoning_calculation=zoning_result(inconsistent), assumptions=assumptions()
    )
    assert result.status is UnitCapacityStatus.UNRESOLVED_ENVELOPE
    assert result.estimate is None


def test_assumption_provenance_is_separate_from_zoning_evidence() -> None:
    result = estimate_units_from_zoning_calculation(
        zoning_calculation=zoning_result(envelope()), assumptions=assumptions()
    )
    assert result.estimate is not None
    dumped = result.estimate.model_dump()
    assert dumped["assumption_source"] == "user_provided"
    assert dumped["assumption_name"] == "User scenario"
    assert dumped["assumption_notes"] == []
    assert dumped["envelope_source_section_indexes"] == [0, 1]
    assert "unit_count_source_sections" not in dumped
