from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from typing import Any

from src.schemas.development_scenario import (
    DevelopmentScenarioResult,
    FootprintCalculationMode,
    PreliminaryEnvelopeSummary,
    ScenarioCalculationStatus,
)


def _payload(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return dict(value)


def _result_id(result: DevelopmentScenarioResult) -> str:
    encoded = json.dumps(
        result.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(encoded).hexdigest()[:16]


def build_preliminary_envelope_summary(
    *,
    scenario_result: DevelopmentScenarioResult | dict[str, Any] | None,
    legacy_envelope: Any | None = None,
) -> PreliminaryEnvelopeSummary:
    """Adapt the current scenario first; legacy calculations are fallback only."""
    if scenario_result is not None:
        scenario = (
            scenario_result
            if isinstance(scenario_result, DevelopmentScenarioResult)
            else DevelopmentScenarioResult.model_validate(scenario_result)
        )
        calculations = scenario.calculations
        footprint = calculations.get("buildable_footprint")
        gross = calculations.get("gross_floor_area")
        units = calculations.get("estimated_units")
        height = calculations.get("height_check")
        assumption_based = (
            scenario.footprint_calculation_mode
            is FootprintCalculationMode.USER_ASSUMED_FLOOR_PLATE
            or (
                footprint is not None
                and footprint.status
                is ScenarioCalculationStatus.ASSUMPTION_BASED_ESTIMATE
            )
        )
        assumptions = []
        if assumption_based and footprint and footprint.basis:
            assumptions.append(footprint.basis)
        for calculation in (gross, units, height):
            if calculation:
                assumptions.extend(
                    name
                    for name, origin in calculation.input_origins.items()
                    if origin.value == "user_assumption"
                )
        height_check = (
            scenario.lot_eligibility.checks.get("height")
            if scenario.lot_eligibility
            else None
        )
        refs = []
        for calculation in (footprint, gross, units, height):
            if calculation:
                refs.extend(calculation.source_refs)
        unique_refs = {
            (ref.document_id, ref.section_id, ref.page_number, ref.source_index): ref
            for ref in refs
        }
        return PreliminaryEnvelopeSummary(
            result_id=_result_id(scenario),
            footprint_value_sqft=footprint.raw_value if footprint else None,
            footprint_status=footprint.status.value if footprint else "blocked",
            footprint_basis=footprint.basis if footprint else None,
            gross_floor_area_sqft=gross.raw_value if gross else None,
            gross_floor_area_status=gross.status.value if gross else "blocked",
            gross_floor_area_basis=gross.basis if gross else None,
            estimated_units=int(units.value) if units and units.value is not None else None,
            estimated_units_status=units.status.value if units else "blocked",
            estimated_units_basis=units.basis if units else None,
            scenario_height_ft=height.raw_value if height else None,
            height_status=height_check.status if height_check else None,
            controlling_constraints=[
                value for value in scenario.constraints.values()
                if value and value != "Requires review"
            ],
            assumptions_used=list(dict.fromkeys(assumptions)),
            source_refs=list(unique_refs.values()),
            warnings=list(dict.fromkeys(
                [
                    *scenario.warnings,
                    *(
                        footprint.warnings
                        if footprint else []
                    ),
                ]
            )),
        )

    legacy = _payload(legacy_envelope)
    footprint = _payload(legacy.get("maximum_footprint"))
    gross = _payload(legacy.get("gross_envelope"))
    units = _payload(legacy.get("estimated_unit_capacity"))
    return PreliminaryEnvelopeSummary(
        footprint_value_sqft=(
            Decimal(str(footprint["value"])) if footprint.get("value") is not None else None
        ),
        footprint_status=str(footprint.get("status") or "not_calculable"),
        footprint_basis=footprint.get("explanation"),
        gross_floor_area_sqft=(
            Decimal(str(gross["value"])) if gross.get("value") is not None else None
        ),
        gross_floor_area_status=str(gross.get("status") or "not_calculable"),
        gross_floor_area_basis=gross.get("explanation"),
        estimated_units=(
            int(units["value"]) if units.get("value") is not None else None
        ),
        estimated_units_status=str(units.get("status") or "not_calculable"),
        estimated_units_basis=(
            units.get("explanation")
            if units.get("value") is not None
            else "A unit estimate requires a usable building footprint or a selected development option."
        ),
        scenario_height_ft=None,
        warnings=[],
    )
