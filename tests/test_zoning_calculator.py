from __future__ import annotations

from src.calculations.zoning_calculator import (
    calculate_zoning_envelope,
)
from src.calculations.story_limit import select_story_limit, supporting_source_section_indexes
from src.schemas.zoning_calculation import CalculationBasis, CalculationStatus
from src.schemas.zoning_rules import (
    ApprovalPath,
    EvidenceTarget,
    RuleField,
    SourceSection,
    StoryLimitTier,
    ZoningRules,
)


def make_rules(*, tiers: list[StoryLimitTier] | None = None, top_stories: int | None = None, top_path: ApprovalPath | None = ApprovalPath.BY_RIGHT, coverage: float | None = 60.0) -> ZoningRules:
    tiers = tiers or []
    sources: list[SourceSection] = []
    if tiers:
        sources.append(SourceSection(chunk_id="stories", document_id="doc", document_title="Code", section_title="Height", page_number=1, supporting_text="Story tiers.", supports=[EvidenceTarget(field=RuleField.STORY_LIMIT_TIERS, item_index=None)]))
    if top_stories is not None:
        sources.append(SourceSection(chunk_id="cap", document_id="doc", document_title="Code", section_title="Height", page_number=1, supporting_text="Story cap.", supports=[EvidenceTarget(field=RuleField.MAX_STORIES, item_index=None)]))
    if coverage is not None:
        sources.append(SourceSection(chunk_id="coverage", document_id="doc", document_title="Code", section_title="Coverage", page_number=2, supporting_text="Coverage cap.", supports=[EvidenceTarget(field=RuleField.MAX_LOT_COVERAGE_PCT, item_index=None)]))
    return ZoningRules(permitted_uses=[], conditional_uses=[], bonus_based_rules=[], variance_dependent_rules=[], unknown_rules=[], max_stories=top_stories, max_stories_approval_path=top_path if top_stories is not None else None, max_height_ft=None, max_lot_coverage_pct=coverage, min_front_setback_ft=None, min_rear_setback_ft=None, min_side_setback_ft=None, parking_rules=[], lot_size_conditions=[], story_limit_tiers=tiers, frontage_conditions=[], affordable_housing_rules=[], uncertainties=[], source_sections=sources)


def tier(stories: int = 5, path: ApprovalPath = ApprovalPath.BY_RIGHT) -> StoryLimitTier:
    return StoryLimitTier(description="4,000 through 8,999", min_lot_area_sq_ft=4000.0, max_lot_area_sq_ft=8999.0, min_inclusive=True, max_inclusive=True, max_stories=stories, approval_path=path)


def _calculate(*, lot_area_sq_ft: float | None, rules: ZoningRules):
    selection = (
        select_story_limit(lot_area_sq_ft, rules)
        if lot_area_sq_ft is not None
        else None
    )
    return calculate_zoning_envelope(
        lot_area_sq_ft=lot_area_sq_ft,
        rules=rules,
        story_limit_selection=selection,
    )


def test_orchestration_calculates_with_evidence() -> None:
    result = _calculate(lot_area_sq_ft=6675.0, rules=make_rules(tiers=[tier()]))
    assert result.status is CalculationStatus.CALCULATED
    assert result.envelope is not None
    assert result.envelope.story_limit_source_section_indexes == [0]
    assert result.envelope.coverage_source_section_indexes == [1]


def test_general_cap_without_tiers() -> None:
    result = _calculate(lot_area_sq_ft=6675.0, rules=make_rules(top_stories=4))
    assert result.story_limit is not None and result.story_limit.max_stories == 4


def test_missing_inputs_do_not_infer() -> None:
    missing_area = _calculate(lot_area_sq_ft=None, rules=make_rules(tiers=[tier()]))
    assert missing_area.unresolved_inputs == ["lot_area_sq_ft"]
    missing_coverage = _calculate(lot_area_sq_ft=6675.0, rules=make_rules(tiers=[tier()], coverage=None))
    assert missing_coverage.envelope is None
    assert missing_coverage.unresolved_inputs == ["max_lot_coverage_pct"]


def test_tier_and_general_cap_conflict_stops_envelope() -> None:
    result = _calculate(lot_area_sq_ft=6675.0, rules=make_rules(tiers=[tier(5)], top_stories=6))
    assert result.status is CalculationStatus.CONFLICTING_RULES
    assert result.envelope is None
    assert result.story_limit is not None
    assert result.story_limit.max_stories is None


def test_equal_tier_and_general_cap_retain_both_evidence_sets() -> None:
    result = _calculate(
        lot_area_sq_ft=6675.0,
        rules=make_rules(tiers=[tier(5)], top_stories=5),
    )
    assert result.status is CalculationStatus.CALCULATED
    assert result.envelope is not None
    assert result.envelope.story_limit_source_section_indexes == [0, 1]
    assert any("both exist and agree" in warning for warning in result.warnings)


def test_unknown_general_cap_path_stops_envelope() -> None:
    result = _calculate(
        lot_area_sq_ft=6675.0,
        rules=make_rules(top_stories=4, top_path=ApprovalPath.UNKNOWN),
    )
    assert result.status is CalculationStatus.UNKNOWN_RULE
    assert result.envelope is None
    assert result.story_limit is not None
    assert result.story_limit.max_stories is None


def test_supporting_indexes_follow_source_order_without_duplicates() -> None:
    rules = make_rules(tiers=[tier()])
    rules.source_sections.insert(
        0,
        SourceSection(
            chunk_id="unrelated",
            document_id="doc",
            document_title="Code",
            section_title="Uses",
            page_number=1,
            supporting_text="Unrelated.",
            supports=[EvidenceTarget(field=RuleField.UNCERTAINTIES, item_index=0)],
        ),
    )
    rules.uncertainties.append("Unrelated uncertainty")
    rules.source_sections[1].supports.append(
        EvidenceTarget(field=RuleField.STORY_LIMIT_TIERS, item_index=0)
    )
    assert supporting_source_section_indexes(
        rules, RuleField.STORY_LIMIT_TIERS, 0
    ) == [1]


def test_unknown_path_stops_envelope() -> None:
    result = _calculate(lot_area_sq_ft=6675.0, rules=make_rules(tiers=[tier(path=ApprovalPath.UNKNOWN)]))
    assert result.status is CalculationStatus.UNKNOWN_RULE
    assert result.envelope is None


def test_non_by_right_scenario_is_labeled() -> None:
    result = _calculate(lot_area_sq_ft=6675.0, rules=make_rules(tiers=[tier(path=ApprovalPath.CONDITIONAL)]))
    assert result.envelope is not None
    assert result.envelope.calculation_basis is CalculationBasis.CONDITIONAL_SCENARIO
    assert any("not a by-right" in warning for warning in result.warnings)
