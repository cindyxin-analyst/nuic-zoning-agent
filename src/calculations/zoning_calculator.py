from __future__ import annotations

import math

from src.calculations.preliminary_envelope import calculate_preliminary_envelope
from src.calculations.story_limit import (
    MismatchedStoryLimitDeterminationError,
    MissingStoryLimitDeterminationError,
    supporting_source_section_indexes,
)
from src.schemas.property import PropertyRecord
from src.schemas.zoning_calculation import (
    CalculationStatus,
    StoryLimitDetermination,
    ZoningCalculationResult,
)
from src.schemas.zoning_rules import RuleField, ZoningRules


def _invalid_area(value: object) -> bool:
    return (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or float(value) <= 0
    )


def calculate_zoning_envelope(
    *,
    lot_area_sq_ft: float | None,
    rules: ZoningRules,
    story_limit_selection: StoryLimitDetermination | None,
) -> ZoningCalculationResult:
    """Calculate an envelope from a separately selected story rule."""

    if lot_area_sq_ft is None or _invalid_area(lot_area_sq_ft):
        reported_area = (
            float(lot_area_sq_ft)
            if isinstance(lot_area_sq_ft, (int, float))
            and not isinstance(lot_area_sq_ft, bool)
            and math.isfinite(float(lot_area_sq_ft))
            else None
        )
        return ZoningCalculationResult(
            status=CalculationStatus.INSUFFICIENT_INPUT,
            lot_area_sq_ft=reported_area,
            story_limit=None,
            envelope=None,
            warnings=[f"A finite positive authoritative lot area is required; got {lot_area_sq_ft!r}."],
            unresolved_inputs=["lot_area_sq_ft"],
        )
    area = float(lot_area_sq_ft)
    if story_limit_selection is None:
        raise MissingStoryLimitDeterminationError(
            "A story-limit determination must be produced before development calculation."
        )
    if story_limit_selection.lot_area_sq_ft != area:
        raise MismatchedStoryLimitDeterminationError(
            "The story-limit determination lot area does not match the calculation lot area."
        )
    story = story_limit_selection.model_copy(deep=True)
    warnings = [
        message for message in story.messages if "both exist and agree" in message
    ]
    if story.status is not CalculationStatus.CALCULATED:
        return ZoningCalculationResult(
            status=story.status,
            lot_area_sq_ft=area,
            story_limit=story,
            envelope=None,
            warnings=warnings + story.messages,
            unresolved_inputs=["max_stories"],
        )
    if rules.max_lot_coverage_pct is None:
        return ZoningCalculationResult(
            status=CalculationStatus.INSUFFICIENT_INPUT,
            lot_area_sq_ft=area,
            story_limit=story,
            envelope=None,
            warnings=warnings + ["No extracted maximum lot coverage is available."],
            unresolved_inputs=["max_lot_coverage_pct"],
        )
    envelope = calculate_preliminary_envelope(
        area,
        rules.max_lot_coverage_pct,
        story.max_stories,
        calculation_basis=story.calculation_basis,
        approval_path=story.approval_path,
        coverage_source_section_indexes=supporting_source_section_indexes(
            rules, RuleField.MAX_LOT_COVERAGE_PCT
        ),
        story_limit_source_section_indexes=story.matched_source_section_indexes,
    )
    return ZoningCalculationResult(
        status=CalculationStatus.CALCULATED,
        lot_area_sq_ft=area,
        story_limit=story,
        envelope=envelope,
        warnings=warnings + envelope.warnings,
        unresolved_inputs=[],
    )


def calculate_property_zoning_envelope(
    property_record: PropertyRecord,
    rules: ZoningRules,
    *,
    story_limit_selection: StoryLimitDetermination | None,
) -> ZoningCalculationResult:
    """Calculate from PropertyRecord's authoritative lot_area_sqft field."""

    return calculate_zoning_envelope(
        lot_area_sq_ft=property_record.lot_area_sqft,
        rules=rules,
        story_limit_selection=story_limit_selection,
    )
