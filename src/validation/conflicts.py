from __future__ import annotations

import math
import re
from collections import defaultdict
from typing import Any

from src.schemas.regulatory_assertion import ListSemantics, RegulatoryAssertion


PERCENTAGE_FIELDS = {"max_lot_coverage_pct", "max_building_coverage_percent", "coverage"}
HEIGHT_FIELDS = {
    "max_height_ft",
    "min_front_setback_ft",
    "min_rear_setback_ft",
    "min_side_setback_ft",
    "rear_setback_ft",
    "front_setback_ft",
    "side_setback_ft",
}
STORY_FIELDS = {"max_stories", "maximum_stories"}
AREA_FIELDS = {"lot_area_sqft", "coverage_limited_footprint_sq_ft"}
SET_LIST_FIELDS = {"permitted_uses", "conditional_uses", "prohibited_uses"}
ORDERED_LIST_FIELDS = {"procedural_steps", "priority_rules", "approval_sequence"}


class NormalizationError(ValueError):
    """Raised when a regulatory value cannot be canonically normalized."""


def _group_dimension(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.strip().casefold().split())
    return normalized or None


def _number(value: Any) -> float:
    if isinstance(value, bool):
        raise NormalizationError("Boolean is not a regulatory numeric value.")
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    if isinstance(value, str):
        match = re.fullmatch(
            r"\s*([-+]?\d+(?:\.\d+)?)\s*(?:%|ft|feet|foot|sq\.?\s*ft|square feet)?\s*",
            value,
            re.IGNORECASE,
        )
        if match:
            return float(match.group(1))
    raise NormalizationError(f"Unsupported numeric value: {value!r}.")


def list_semantics_for_field(field_name: str) -> ListSemantics:
    field = field_name.casefold()
    if field in SET_LIST_FIELDS:
        return ListSemantics.SET
    if field in ORDERED_LIST_FIELDS:
        return ListSemantics.ORDERED
    return ListSemantics.UNKNOWN


def assertion_list_semantics(assertion: RegulatoryAssertion) -> ListSemantics:
    """Infer only for legacy assertions that predate the explicit schema field."""
    if assertion.list_semantics is not None:
        return assertion.list_semantics
    return list_semantics_for_field(assertion.field_name)


def normalize_regulatory_value(
    field_name: str,
    value: Any,
    *,
    list_semantics: ListSemantics | None = None,
) -> Any:
    """Normalize values using field-specific semantics without mutating the source."""
    field = field_name.casefold()
    if field in STORY_FIELDS:
        number = _number(value)
        if not number.is_integer() or number <= 0:
            raise NormalizationError(f"Stories must be a positive integer: {value!r}.")
        return int(number)
    if field in PERCENTAGE_FIELDS:
        number = _number(value)
        is_percent_string = isinstance(value, str) and "%" in value
        if is_percent_string:
            canonical = number
        elif 0 <= number <= 1:
            canonical = number * 100
        else:
            canonical = number
        if not 0 <= canonical <= 100:
            raise NormalizationError(f"Percentage is outside 0-100: {value!r}.")
        return round(canonical, 9)
    if field in HEIGHT_FIELDS or field in AREA_FIELDS:
        number = _number(value)
        if number < 0:
            raise NormalizationError(f"Measurement cannot be negative: {value!r}.")
        return round(number, 9)
    if isinstance(value, str):
        return " ".join(value.strip().casefold().split())
    if isinstance(value, dict):
        return tuple(
            sorted(
                (
                    str(key),
                    normalize_regulatory_value(
                        field_name, item, list_semantics=list_semantics
                    ),
                )
                for key, item in value.items()
            )
        )
    if isinstance(value, (list, tuple, set, frozenset)):
        semantics = list_semantics or list_semantics_for_field(field_name)
        if semantics is ListSemantics.UNKNOWN:
            raise NormalizationError(
                f"List semantics are unknown for field {field_name!r}."
            )
        normalized = [
            normalize_regulatory_value(
                field_name, item, list_semantics=semantics
            )
            for item in value
        ]
        if semantics is ListSemantics.SET:
            return tuple(sorted(normalized, key=repr))
        return tuple(normalized)
    return value


def active_assertions(
    assertions: list[RegulatoryAssertion],
) -> tuple[list[RegulatoryAssertion], dict[str, Any]]:
    """Apply only explicit status/supersession precedence, never latest-date-wins."""
    explicitly_superseded = {
        document_id
        for assertion in assertions
        for document_id in assertion.supersedes
        if assertion.document_status not in {"superseded", "inactive"}
    }
    active = [
        assertion
        for assertion in assertions
        if assertion.official
        and assertion.document_status not in {"superseded", "inactive"}
        and assertion.source_document_id not in explicitly_superseded
    ]
    return active, {
        "excluded_superseded_document_ids": sorted(explicitly_superseded),
        "precedence_basis": "explicit_status_or_supersedes_only",
    }


def detect_source_conflicts(
    assertions: list[RegulatoryAssertion],
) -> tuple[dict[str, list[RegulatoryAssertion]], list[dict[str, Any]]]:
    """Return unresolved same-field/scope/kind conflicts and normalization failures."""
    active, _ = active_assertions(assertions)
    grouped: dict[tuple[str, str | None, str | None], list[RegulatoryAssertion]] = defaultdict(list)
    failures: list[dict[str, Any]] = []
    for assertion in active:
        grouped[
            (
                assertion.field_name,
                _group_dimension(assertion.regulatory_scope),
                _group_dimension(assertion.standard_kind),
            )
        ].append(assertion)

    conflicts: dict[str, list[RegulatoryAssertion]] = {}
    for (field_name, _scope, _kind), values in grouped.items():
        canonical: dict[str, list[RegulatoryAssertion]] = defaultdict(list)
        for assertion in values:
            try:
                raw_value = (
                    assertion.raw_value
                    if assertion.raw_value is not None
                    else assertion.value
                )
                comparison_value = (
                    assertion.canonical_value
                    if assertion.canonical_value is not None
                    else raw_value
                )
                semantics = assertion_list_semantics(assertion)
                normalized = normalize_regulatory_value(
                    field_name,
                    comparison_value,
                    list_semantics=semantics,
                )
            except NormalizationError as exc:
                failures.append(
                    {
                        "field_name": field_name,
                        "source_document_id": assertion.source_document_id,
                        "error": str(exc),
                    }
                )
                continue
            canonical[f"{semantics.value}:{normalized!r}"].append(assertion)
        if len(canonical) > 1:
            conflicts.setdefault(field_name, []).extend(values)
    return conflicts, failures
