from __future__ import annotations

import re
from enum import Enum
from typing import Annotated

from pydantic import Field, StrictFloat, field_validator

from src.schemas.zoning_calculation import CalculationBaseModel, CalculationBasis
from src.schemas.zoning_rules import ApprovalPath


PositiveStrictFloat = Annotated[StrictFloat, Field(gt=0)]
PercentageStrictFloat = Annotated[StrictFloat, Field(gt=0, le=100)]


class PlanningAssumptionSource(str, Enum):
    USER_PROVIDED = "user_provided"
    COMPANY_STANDARD = "company_standard"
    PROJECT_SPECIFIC = "project_specific"
    EXPLICIT_SCENARIO = "explicit_scenario"


class UnitCountRoundingPolicy(str, Enum):
    FLOOR = "floor"
    NEAREST_HALF_UP = "nearest_half_up"


class UnitCapacityStatus(str, Enum):
    CALCULATED = "calculated"
    INSUFFICIENT_INPUT = "insufficient_input"
    INVALID_INPUT = "invalid_input"
    UNRESOLVED_ENVELOPE = "unresolved_envelope"


class UnitCapacityAssumptions(CalculationBaseModel):
    """Typed company or project assumptions for early unit planning."""

    planning_efficiency_pct: PercentageStrictFloat
    average_unit_size_sq_ft: PositiveStrictFloat
    rounding_policy: UnitCountRoundingPolicy = UnitCountRoundingPolicy.FLOOR
    source: PlanningAssumptionSource
    assumption_name: str = Field(min_length=1)
    notes: list[str]

    @field_validator("assumption_name")
    @classmethod
    def validate_assumption_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("assumption_name cannot be empty.")
        return value

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, values: list[str]) -> list[str]:
        seen: set[str] = set()
        for index, value in enumerate(values):
            if not value.strip():
                raise ValueError(f"notes[{index}] cannot be empty.")
            normalized = re.sub(r"\s+", " ", value).strip().casefold()
            if normalized in seen:
                raise ValueError(f"Duplicate assumption note: {value!r}.")
            seen.add(normalized)
        return values


class PreliminaryUnitCapacityEstimate(CalculationBaseModel):
    status: UnitCapacityStatus
    preliminary_gross_envelope_sq_ft: float
    planning_efficiency_pct: float
    estimated_usable_residential_area_sq_ft: float
    average_unit_size_sq_ft: float
    raw_estimated_unit_capacity: float
    preliminary_unit_planning_estimate: int
    rounding_policy: UnitCountRoundingPolicy
    calculation_basis: CalculationBasis
    approval_path: ApprovalPath | None
    assumption_source: PlanningAssumptionSource
    assumption_name: str
    assumption_notes: list[str]
    envelope_source_section_indexes: list[int]
    formula: str
    warnings: list[str]
    disclaimer: str


class UnitCapacityCalculationResult(CalculationBaseModel):
    status: UnitCapacityStatus
    estimate: PreliminaryUnitCapacityEstimate | None
    unresolved_inputs: list[str]
    warnings: list[str]
