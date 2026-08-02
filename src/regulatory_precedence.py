from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from src.schemas.regulatory_precedence import (
    RegulatoryConflict,
    RegulatoryPrecedenceResult,
    RegulatoryRule,
)


DEFAULT_REGULATORY_PRECEDENCE = [
    "redevelopment_plan",
    "redevelopment_plan_amendment",
    "overlay_ordinance",
    "municipal_zoning_ordinance",
    "official_zoning_map",
    "official_administrative_guidance",
    "prior_board_approval_precedent",
    "third_party_informational_source",
]


def _scope_applies(rule: RegulatoryRule, context: Mapping[str, Any]) -> bool:
    if not rule.spatial_scope:
        return True
    scopes = {
        str(value).strip().casefold()
        for value in context.values()
        if value not in (None, "") and not isinstance(value, (dict, list))
    }
    scopes.update(str(item).strip().casefold() for value in context.values()
                  if isinstance(value, list) for item in value)
    return rule.spatial_scope.strip().casefold() in scopes


def _active(rule: RegulatoryRule, analysis_date: date) -> bool:
    start = rule.valid_from or rule.effective_date
    return (
        rule.is_current
        and rule.rule_status not in {"expired", "superseded", "inactive"}
        and (start is None or start <= analysis_date)
        and (rule.valid_to is None or analysis_date <= rule.valid_to)
    )


def resolve_regulatory_precedence(
    candidate_rules: Sequence[RegulatoryRule | Mapping[str, Any]],
    zoning_context: Mapping[str, Any],
    analysis_date: date,
    *,
    precedence: Sequence[str] | None = None,
) -> RegulatoryPrecedenceResult:
    """Resolve current applicable rules deterministically and fail closed on ties."""
    order = list(precedence or DEFAULT_REGULATORY_PRECEDENCE)
    ranks = {name: index for index, name in enumerate(order)}
    rules = [
        item if isinstance(item, RegulatoryRule) else RegulatoryRule.model_validate(item)
        for item in candidate_rules
    ]
    active: list[RegulatoryRule] = []
    excluded: list[str] = []
    for rule in rules:
        if _active(rule, analysis_date) and _scope_applies(rule, zoning_context):
            active.append(rule)
        else:
            excluded.append(rule.rule_id)

    explicitly_superseded = {
        document_id
        for rule in active
        for document_id in rule.supersedes_document_ids
    }
    active = [
        rule for rule in active
        if rule.source_document_id not in explicitly_superseded
    ]
    excluded.extend(
        rule.rule_id for rule in rules
        if rule.source_document_id in explicitly_superseded and rule.rule_id not in excluded
    )

    selected: dict[str, RegulatoryRule] = {}
    conflicts: list[RegulatoryConflict] = []
    for rule_type in sorted({rule.rule_type for rule in active}):
        group = [rule for rule in active if rule.rule_type == rule_type]
        best_rank = min(ranks.get(rule.document_type, len(order)) for rule in group)
        controlling = [
            rule for rule in group
            if ranks.get(rule.document_type, len(order)) == best_rank
        ]
        distinct = {repr(rule.value) for rule in controlling}
        if len(distinct) > 1:
            conflicts.append(RegulatoryConflict(
                rule_type=rule_type,
                candidate_values=[rule.value for rule in controlling],
                candidate_sources=[rule.source_document_id for rule in controlling],
                conflict_reason="Equally controlling current sources state different values.",
                resolution_status="requires_review",
            ))
            continue
        chosen = sorted(
            controlling,
            key=lambda rule: (
                rule.effective_date or date.min,
                rule.source_document_id,
                rule.rule_id,
            ),
            reverse=True,
        )[0]
        guidance_conflicts = [
            rule for rule in group
            if rule.document_type == "official_administrative_guidance"
            and repr(rule.value) != repr(chosen.value)
        ]
        if guidance_conflicts:
            conflicts.append(RegulatoryConflict(
                rule_type=rule_type,
                candidate_values=[chosen.value, *[rule.value for rule in guidance_conflicts]],
                candidate_sources=[chosen.source_document_id, *[
                    rule.source_document_id for rule in guidance_conflicts
                ]],
                conflict_reason=(
                    "Official administrative guidance conflicts with a higher-authority "
                    "current regulation and cannot override it."
                ),
                resolution_status="requires_review",
            ))
            continue
        selected[rule_type] = chosen

    failed = bool(conflicts)
    return RegulatoryPrecedenceResult(
        selected_rules={} if failed else selected,
        conflicts=conflicts,
        excluded_rule_ids=sorted(set(excluded)),
        status="requires_review" if failed else "resolved",
        review_message="Requires Review" if failed else None,
    )
