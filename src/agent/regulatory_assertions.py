from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel

from src.schemas.property import ZoningRecord
from src.schemas.regulatory_assertion import ListSemantics, RegulatoryAssertion
from src.schemas.structured_zoning_answer import (
    FindingStatus,
    StructuredZoningAnswer,
    ZoningTopic,
)
from src.schemas.zoning_rules import RuleField, ZoningRules
from src.schemas.zoning_calculation import CalculationStatus, StoryLimitDetermination


MAXIMUM_FIELDS = {
    RuleField.MAX_STORIES,
    RuleField.MAX_HEIGHT_FT,
    RuleField.MAX_LOT_COVERAGE_PCT,
}
MINIMUM_FIELDS = {
    RuleField.MIN_FRONT_SETBACK_FT,
    RuleField.MIN_REAR_SETBACK_FT,
    RuleField.MIN_SIDE_SETBACK_FT,
}
SET_FIELDS = {
    RuleField.PERMITTED_USES,
    RuleField.CONDITIONAL_USES,
}


def _scope(zoning_context: ZoningRecord) -> str | None:
    return (
        getattr(zoning_context, "subdistrict", None)
        or getattr(zoning_context, "zone_name", None)
        or zoning_context.base_zone
        or zoning_context.redevelopment_plan
    )


def _standard_kind(field: RuleField) -> str | None:
    if field in MAXIMUM_FIELDS:
        return "maximum"
    if field in MINIMUM_FIELDS:
        return "minimum"
    if field is RuleField.PERMITTED_USES:
        return "permitted"
    if field is RuleField.CONDITIONAL_USES:
        return "conditional"
    if field is RuleField.PARKING_RULES:
        return "parking_requirement"
    return None


def _json_value(value: Any) -> Any:
    return value.model_dump(mode="python") if isinstance(value, BaseModel) else value


def _audited_story_tier_selection(
    rules: ZoningRules,
    selection: StoryLimitDetermination | None,
) -> tuple[int, Any, set[int], dict[str, Any]] | None:
    """Return a selection only when the calculation matches the extracted tier exactly."""
    if selection is None:
        return None
    index = selection.matched_tier_index
    if (
        selection.status is not CalculationStatus.CALCULATED
        or index is None
        or index < 0
        or index >= len(rules.story_limit_tiers)
    ):
        return None
    tier = rules.story_limit_tiers[index]
    if (
        selection.matched_tier != tier
        or selection.max_stories != tier.max_stories
    ):
        return None
    source_indexes = {
        source_index
        for source_index, source in enumerate(rules.source_sections)
        if any(
            target.field is RuleField.STORY_LIMIT_TIERS
            and target.item_index in (None, index)
            for target in source.supports
        )
    }
    if source_indexes != set(selection.matched_source_section_indexes):
        return None
    basis = {
        "selection_type": "story_tier",
        "selected_tier_index": index,
        "selected_tier_id": f"tier_{index}",
        "selection_basis": "lot_area_range",
        "site_fact_dependencies": ["lot_area_sq_ft"],
        "site_fact_values": {"lot_area_sq_ft": selection.lot_area_sq_ft},
        "site_fact_units": {"lot_area_sq_ft": "sq_ft"},
        "source_indexes": sorted(source_indexes),
        "assertion_value_origin": "story_limit_tier.max_stories",
        "calculation_status": selection.status.value,
        "tier_min_lot_area_sq_ft": tier.min_lot_area_sq_ft,
        "tier_max_lot_area_sq_ft": tier.max_lot_area_sq_ft,
        "tier_min_inclusive": tier.min_inclusive,
        "tier_max_inclusive": tier.max_inclusive,
        "tier_approval_path": tier.approval_path.value,
    }
    return index, tier, source_indexes, basis


def build_regulatory_assertions(
    rules: ZoningRules,
    *,
    zoning_context: ZoningRecord,
    documents: Sequence[Any],
    story_limit_selection: StoryLimitDetermination | None = None,
) -> list[RegulatoryAssertion]:
    """Convert validated field targets into deterministic Phase 10 assertions."""
    document_map = {item.document_id: item for item in documents}
    assertions: list[RegulatoryAssertion] = []
    seen: set[tuple[str, str, str, str]] = set()
    story_selection = _audited_story_tier_selection(rules, story_limit_selection)
    for source_index, source in enumerate(rules.source_sections):
        document = document_map.get(source.document_id)
        targets_by_field: dict[RuleField, list[int | None]] = {}
        for target in source.supports:
            targets_by_field.setdefault(target.field, []).append(target.item_index)
        for field, indexes in targets_by_field.items():
            if field is RuleField.STORY_LIMIT_TIERS:
                if story_selection is None:
                    continue
                tier_index, tier, matched_story_sources, selection_basis = story_selection
                if source_index not in matched_story_sources:
                    continue
                field_name = RuleField.MAX_STORIES.value
                # The assertion value comes from Phase 7 extraction. Calculation
                # selects the applicable tier but never supplies the rule value.
                raw_value = tier.max_stories
            else:
                field_name = field.value
                field_value = getattr(rules, field_name)
                if isinstance(field_value, list) and None not in indexes:
                    raw_value = [_json_value(field_value[index]) for index in indexes if index is not None]
                else:
                    raw_value = field_value
            raw_value = _json_value(raw_value)
            key = (
                field_name,
                source.document_id,
                source.chunk_id,
                repr(raw_value),
            )
            if key in seen:
                continue
            seen.add(key)
            assertions.append(
                RegulatoryAssertion(
                    field_name=field_name,
                    value=raw_value,
                    raw_value=raw_value,
                    list_semantics=(
                        ListSemantics.SET
                        if field in SET_FIELDS
                        else ListSemantics.UNKNOWN
                    ),
                    source_document_id=source.document_id,
                    source_section_id=source.chunk_id,
                    source_chunk_id=source.chunk_id,
                    page_number=source.page_number,
                    section_title=source.section_title,
                    quoted_text=source.supporting_text,
                    document_status=getattr(document, "status", None),
                    regulatory_scope=_scope(zoning_context),
                    standard_kind=("maximum" if field is RuleField.STORY_LIMIT_TIERS else _standard_kind(field)),
                    is_official=None,
                    metadata={
                        "phase": "phase10",
                        "source_section_target_indexes": indexes,
                        "original_field_name": field.value,
                        **(
                            {
                                "selected_story_tier_index": tier_index,
                                "story_tier_selection_basis": selection_basis,
                            }
                            if field is RuleField.STORY_LIMIT_TIERS
                            else {}
                        ),
                    },
                )
            )
    return assertions


TOPIC_FIELDS = {
    ZoningTopic.PERMITTED_USES: "permitted_uses",
    ZoningTopic.PROHIBITED_USES: "prohibited_uses",
    ZoningTopic.CONDITIONAL_USES: "conditional_uses",
    ZoningTopic.PARKING: "parking_rules",
}


def build_assertions_from_structured_answer(
    answer: StructuredZoningAnswer,
) -> list[RegulatoryAssertion]:
    """Preserve only found, cited Phase 7 values with explicit topic bindings."""
    assertions: list[RegulatoryAssertion] = []
    seen: set[tuple[str, str, str, str]] = set()
    for finding in answer.findings:
        field_name = TOPIC_FIELDS.get(finding.topic)
        if finding.status is not FindingStatus.FOUND or field_name is None:
            continue
        standard_kind = {
            "permitted_uses": "permitted",
            "conditional_uses": "conditional",
            "parking_rules": "parking_requirement",
        }.get(field_name)
        raw_values = [value.value for value in finding.values]
        for citation in finding.citations:
            key = (field_name, citation.document_id, citation.chunk_id, repr(raw_values))
            if key in seen:
                continue
            seen.add(key)
            assertions.append(
                RegulatoryAssertion(
                        field_name=field_name,
                        value=raw_values,
                    raw_value=raw_values,
                    list_semantics=(
                        ListSemantics.SET
                        if field_name
                        in {"permitted_uses", "conditional_uses", "prohibited_uses"}
                        else ListSemantics.UNKNOWN
                    ),
                        source_document_id=citation.document_id,
                        source_section_id=citation.chunk_id,
                        source_chunk_id=citation.chunk_id,
                        page_number=citation.page_number,
                        section_title=citation.section_title,
                        quoted_text=citation.supporting_text,
                        regulatory_scope=answer.zone_name,
                        standard_kind=standard_kind,
                        metadata={
                            "phase": "phase7",
                            "topic": finding.topic.value,
                            "value_names": [value.name for value in finding.values],
                            "qualifiers": [value.qualifier for value in finding.values],
                        },
                )
            )
    return assertions
