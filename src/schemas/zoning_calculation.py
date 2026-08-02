from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict

from src.schemas.zoning_rules import ApprovalPath, StoryLimitTier


class CalculationBaseModel(BaseModel):
    """Strict base model for deterministic calculation results."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class CalculationStatus(str, Enum):
    CALCULATED = "calculated"
    INSUFFICIENT_INPUT = "insufficient_input"
    NO_MATCHING_RULE = "no_matching_rule"
    AMBIGUOUS_RULES = "ambiguous_rules"
    CONFLICTING_RULES = "conflicting_rules"
    UNKNOWN_RULE = "unknown_rule"


class CalculationBasis(str, Enum):
    BY_RIGHT = "by_right"
    CONDITIONAL_SCENARIO = "conditional_scenario"
    BONUS_SCENARIO = "bonus_scenario"
    VARIANCE_SCENARIO = "variance_scenario"
    UNKNOWN = "unknown"


class StoryLimitDetermination(CalculationBaseModel):
    status: CalculationStatus
    lot_area_sq_ft: float
    max_stories: int | None
    approval_path: ApprovalPath | None
    calculation_basis: CalculationBasis
    matched_tier_index: int | None
    matched_tier: StoryLimitTier | None
    matched_source_section_indexes: list[int]
    messages: list[str]


class PreliminaryEnvelopeCalculation(CalculationBaseModel):
    status: CalculationStatus
    lot_area_sq_ft: float
    max_lot_coverage_pct: float
    applied_max_stories: int
    coverage_limited_footprint_sq_ft: float
    preliminary_gross_envelope_sq_ft: float
    calculation_basis: CalculationBasis
    approval_path: ApprovalPath | None
    coverage_source_section_indexes: list[int]
    story_limit_source_section_indexes: list[int]
    formula: str
    warnings: list[str]


class ZoningCalculationResult(CalculationBaseModel):
    status: CalculationStatus
    lot_area_sq_ft: float | None
    story_limit: StoryLimitDetermination | None
    envelope: PreliminaryEnvelopeCalculation | None
    warnings: list[str]
    unresolved_inputs: list[str]
