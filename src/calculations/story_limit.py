from __future__ import annotations

import math
from collections.abc import Sequence

from src.schemas.zoning_calculation import (
    CalculationBasis,
    CalculationStatus,
    StoryLimitDetermination,
)
from src.schemas.zoning_rules import (
    ApprovalPath,
    RuleField,
    SourceSection,
    StoryLimitTier,
    ZoningRules,
)


class StoryLimitDeterminationError(ValueError):
    """Base error for invalid or inconsistent story-limit determination inputs."""


class MissingStoryLimitDeterminationError(StoryLimitDeterminationError):
    """Raised when calculation starts without a prior story-limit determination."""


class MismatchedStoryLimitDeterminationError(StoryLimitDeterminationError):
    """Raised when a determination does not match the calculation site facts."""


def _valid_positive_number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StoryLimitDeterminationError(
            f"{label} must be a finite positive number; got {value!r}."
        )
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise StoryLimitDeterminationError(
            f"{label} must be a finite positive number; got {value!r}."
        )
    return number


def _matches(area: float, tier: StoryLimitTier) -> bool:
    if tier.min_lot_area_sq_ft is not None:
        if area < tier.min_lot_area_sq_ft or (
            area == tier.min_lot_area_sq_ft and not tier.min_inclusive
        ):
            return False
    if tier.max_lot_area_sq_ft is not None:
        if area > tier.max_lot_area_sq_ft or (
            area == tier.max_lot_area_sq_ft and not tier.max_inclusive
        ):
            return False
    return True


def _basis(path: ApprovalPath) -> CalculationBasis:
    return {
        ApprovalPath.BY_RIGHT: CalculationBasis.BY_RIGHT,
        ApprovalPath.CONDITIONAL: CalculationBasis.CONDITIONAL_SCENARIO,
        ApprovalPath.BONUS_BASED: CalculationBasis.BONUS_SCENARIO,
        ApprovalPath.VARIANCE_DEPENDENT: CalculationBasis.VARIANCE_SCENARIO,
        ApprovalPath.UNKNOWN: CalculationBasis.UNKNOWN,
    }[path]


def _source_indexes(
    source_sections: Sequence[SourceSection], tier_index: int
) -> list[int]:
    return [
        index
        for index, source in enumerate(source_sections)
        if any(
            target.field.value == "story_limit_tiers"
            and target.item_index in (None, tier_index)
            for target in source.supports
        )
    ]


def supporting_source_section_indexes(
    rules: ZoningRules,
    field: RuleField,
    item_index: int | None = None,
) -> list[int]:
    """Return ordered source indexes supporting a field or one list item."""
    return [
        source_index
        for source_index, source in enumerate(rules.source_sections)
        if any(
            target.field is field
            and (item_index is None or target.item_index in (None, item_index))
            for target in source.supports
        )
    ]


def determine_story_limit(
    lot_area_sq_ft: float,
    thresholds: Sequence[StoryLimitTier],
    *,
    source_sections: Sequence[SourceSection] = (),
) -> StoryLimitDetermination:
    """Match an exact lot area against extracted numeric story-limit tiers."""

    area = _valid_positive_number(lot_area_sq_ft, "lot_area_sq_ft")
    matches = [(index, tier) for index, tier in enumerate(thresholds) if _matches(area, tier)]
    common = dict(
        lot_area_sq_ft=area,
        approval_path=None,
        calculation_basis=CalculationBasis.UNKNOWN,
        matched_tier_index=None,
        matched_tier=None,
        matched_source_section_indexes=[],
    )
    if not matches:
        return StoryLimitDetermination(
            status=CalculationStatus.NO_MATCHING_RULE,
            max_stories=None,
            messages=[
                f"No extracted story-limit tier applies to lot area {area:g} square feet.",
                "The calculation engine did not fill a gap or choose a nearby interval.",
            ],
            **common,
        )
    if len(matches) > 1:
        return StoryLimitDetermination(
            status=CalculationStatus.AMBIGUOUS_RULES,
            max_stories=None,
            messages=[
                f"Lot area {area:g} square feet matches tiers "
                + ", ".join(str(index) for index, _ in matches)
                + "; no tier was selected."
            ],
            **common,
        )
    index, tier = matches[0]
    basis = _basis(tier.approval_path)
    if tier.approval_path is ApprovalPath.UNKNOWN:
        return StoryLimitDetermination(
            status=CalculationStatus.UNKNOWN_RULE,
            lot_area_sq_ft=area,
            max_stories=None,
            approval_path=tier.approval_path,
            calculation_basis=basis,
            matched_tier_index=index,
            matched_tier=tier,
            matched_source_section_indexes=_source_indexes(source_sections, index),
            messages=["The matching tier has an unknown approval path."],
        )
    return StoryLimitDetermination(
        status=CalculationStatus.CALCULATED,
        lot_area_sq_ft=area,
        max_stories=tier.max_stories,
        approval_path=tier.approval_path,
        calculation_basis=basis,
        matched_tier_index=index,
        matched_tier=tier,
        matched_source_section_indexes=_source_indexes(source_sections, index),
        messages=[f"Lot area {area:g} square feet matches story-limit tier {index}."],
    )


def _select_top_level_story_limit(
    area: float, rules: ZoningRules
) -> StoryLimitDetermination:
    path = rules.max_stories_approval_path
    source_indexes = supporting_source_section_indexes(rules, RuleField.MAX_STORIES)
    if path is None or path is ApprovalPath.UNKNOWN:
        return StoryLimitDetermination(
            status=CalculationStatus.UNKNOWN_RULE,
            lot_area_sq_ft=area,
            max_stories=None,
            approval_path=path,
            calculation_basis=CalculationBasis.UNKNOWN,
            matched_tier_index=None,
            matched_tier=None,
            matched_source_section_indexes=source_indexes,
            messages=["The general story cap has an unknown approval path."],
        )
    return StoryLimitDetermination(
        status=CalculationStatus.CALCULATED,
        lot_area_sq_ft=area,
        max_stories=rules.max_stories,
        approval_path=path,
        calculation_basis=_basis(path),
        matched_tier_index=None,
        matched_tier=None,
        matched_source_section_indexes=source_indexes,
        messages=["Selected the extracted story cap that applies to all lot sizes."],
    )


def select_story_limit(
    lot_area_sq_ft: float,
    rules: ZoningRules,
) -> StoryLimitDetermination:
    """Select and reconcile the applicable story rule before development calculation."""
    area = _valid_positive_number(lot_area_sq_ft, "lot_area_sq_ft")
    if rules.story_limit_tiers:
        selection = determine_story_limit(
            area, rules.story_limit_tiers, source_sections=rules.source_sections
        )
        if selection.status is not CalculationStatus.CALCULATED or rules.max_stories is None:
            return selection
        combined_indexes = sorted(
            set(selection.matched_source_section_indexes)
            | set(supporting_source_section_indexes(rules, RuleField.MAX_STORIES))
        )
        top_path = rules.max_stories_approval_path
        if top_path is None or top_path is ApprovalPath.UNKNOWN:
            return selection.model_copy(
                update={
                    "status": CalculationStatus.UNKNOWN_RULE,
                    "max_stories": None,
                    "messages": selection.messages
                    + ["The concurrent top-level story cap has an unknown approval path."],
                    "matched_source_section_indexes": combined_indexes,
                }
            )
        if selection.max_stories != rules.max_stories or selection.approval_path is not top_path:
            return selection.model_copy(
                update={
                    "status": CalculationStatus.CONFLICTING_RULES,
                    "max_stories": None,
                    "messages": selection.messages
                    + ["The matching tier conflicts with the top-level story cap; human review is required."],
                    "matched_source_section_indexes": combined_indexes,
                }
            )
        return selection.model_copy(
            update={
                "matched_source_section_indexes": combined_indexes,
                "messages": selection.messages
                + ["A matching tier and the top-level story cap both exist and agree."],
            }
        )
    if rules.max_stories is not None:
        return _select_top_level_story_limit(area, rules)
    return StoryLimitDetermination(
        status=CalculationStatus.NO_MATCHING_RULE,
        lot_area_sq_ft=area,
        max_stories=None,
        approval_path=None,
        calculation_basis=CalculationBasis.UNKNOWN,
        matched_tier_index=None,
        matched_tier=None,
        matched_source_section_indexes=[],
        messages=["No extracted story-limit tier or general story cap is available."],
    )
