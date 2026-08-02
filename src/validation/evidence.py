from __future__ import annotations

from collections.abc import Sequence
from enum import Enum
from typing import Any

from pydantic import BaseModel

from src.validation.models import (
    RegulatoryDocumentContext,
    ValidationContext,
)
from src.schemas.regulatory_assertion import RegulatoryAssertion


FIELD_ALIASES = {
    "maximum_stories": "max_stories",
    "building_height.max_stories": "max_stories",
    "max_story_count": "max_stories",
    "story_limit_tiers": "max_stories",
    "maximum_lot_coverage": "max_lot_coverage_pct",
    "building_coverage": "max_lot_coverage_pct",
    "lot_coverage": "max_lot_coverage_pct",
}


def canonicalize_evidence_target_field(field_name: Any) -> str:
    """Normalize an evidence target to one existing canonical zoning-rule field."""
    if isinstance(field_name, Enum):
        field_name = field_name.value
    normalized = str(field_name or "").strip().casefold()
    return FIELD_ALIASES.get(normalized, normalized)


def as_mapping(value: Any) -> dict[str, Any]:
    """Convert supported typed or legacy values to a shallow mapping."""
    if value is None:
        return {}
    if isinstance(value, BaseModel):
        return value.model_dump(mode="python")
    if isinstance(value, dict):
        return value
    data = getattr(value, "__dict__", None)
    return data if isinstance(data, dict) else {}


def field_value(value: Any, name: str, default: Any = None) -> Any:
    mapping = as_mapping(value)
    result = mapping.get(name, default)
    return result.value if isinstance(result, Enum) else result


def collect_evidence_references(rule: Any) -> list[dict[str, Any]]:
    """Collect existing source_sections/citations/evidence without renaming schemas."""
    mapping = as_mapping(rule)
    for key in (
        "source_sections",
        "citations",
        "evidence",
        "rule_sources",
        "document_refs",
    ):
        values = mapping.get(key)
        if isinstance(values, Sequence) and not isinstance(values, (str, bytes)):
            return [as_mapping(item) for item in values]
    return []


def evidence_for_field(rule: Any, field_name: str) -> list[dict[str, Any]]:
    """Return source references that explicitly support one rule field."""
    references = collect_evidence_references(rule)
    matching: list[dict[str, Any]] = []
    for reference in references:
        supports = reference.get("supports")
        if not supports:
            if canonicalize_evidence_target_field(reference.get("field_name")) == canonicalize_evidence_target_field(field_name):
                matching.append(reference)
            continue
        for target in supports:
            target_mapping = as_mapping(target)
            target_field = target_mapping.get("field")
            if isinstance(target_field, Enum):
                target_field = target_field.value
            if canonicalize_evidence_target_field(target_field) == canonicalize_evidence_target_field(field_name):
                matching.append(reference)
                break
    return matching


def has_valid_evidence(
    rule: Any,
    *,
    field_name: str,
    known_documents: Sequence[RegulatoryDocumentContext],
) -> bool:
    """Require an official known document plus a page, section, chunk, or quote locator."""
    return any(
        problem["reason"] == "valid"
        for problem in inspect_evidence_binding(
            rule,
            field_name=field_name,
            known_documents=known_documents,
        )
    )


def _target_fields(reference: dict[str, Any]) -> list[str]:
    supports = reference.get("supports")
    if isinstance(supports, Sequence) and not isinstance(supports, (str, bytes)):
        values = []
        for target in supports:
            mapping = as_mapping(target)
            value = (
                mapping.get("field")
                or mapping.get("field_name")
                or mapping.get("target_field")
                or mapping.get("target_path")
                or mapping.get("rule_name")
                or mapping.get("attribute_name")
                or mapping.get("evidence_for")
            )
            canonical = canonicalize_evidence_target_field(value)
            if canonical:
                values.append(canonical)
        return values
    direct = (
        reference.get("field_name")
        or reference.get("target_field")
        or reference.get("target_path")
        or reference.get("rule_name")
        or reference.get("attribute_name")
        or reference.get("evidence_for")
    )
    canonical = canonicalize_evidence_target_field(direct)
    return [canonical] if canonical else []


def inspect_evidence_binding(
    rule: Any,
    *,
    field_name: str,
    known_documents: Sequence[RegulatoryDocumentContext],
) -> list[dict[str, Any]]:
    """Return stable machine-readable binding outcomes for every source reference."""
    expected = canonicalize_evidence_target_field(field_name)
    known = {
        document.document_id: document
        for document in known_documents
    }
    outcomes: list[dict[str, Any]] = []
    for reference in collect_evidence_references(rule):
        targets = _target_fields(reference)
        if not targets:
            outcomes.append({"reason": "target_missing", "expected_field": expected})
            continue
        if expected not in targets:
            outcomes.append(
                {
                    "reason": "target_mismatch",
                    "expected_field": expected,
                    "actual_fields": targets,
                }
            )
            continue
        document_id = str(
            reference.get("document_id")
            or reference.get("source_document_id")
            or ""
        ).strip()
        if not document_id or document_id not in known:
            outcomes.append(
                {
                    "reason": "document_unknown",
                    "expected_field": expected,
                    "document_id": document_id,
                }
            )
            continue
        document = known[document_id]
        if (
            reference.get("effective_for_current_rule") is False
            or reference.get("superseded_by_document_id")
        ):
            outcomes.append(
                {
                    "reason": "document_superseded",
                    "expected_field": expected,
                    "document_id": document_id,
                    "superseded_by_document_id": reference.get("superseded_by_document_id"),
                }
            )
            continue
        if not document.official:
            outcomes.append(
                {
                    "reason": "document_unofficial",
                    "expected_field": expected,
                    "document_id": document_id,
                }
            )
            continue
        if document.status in {"superseded", "inactive"} or document.superseded_by:
            outcomes.append(
                {
                    "reason": "document_superseded",
                    "expected_field": expected,
                    "document_id": document_id,
                }
            )
            continue
        locator = any(
            str(reference.get(key)).strip() not in ("", "None")
            for key in (
                "chunk_id",
                "section_title",
                "source_section_id",
                "page_number",
                "supporting_text",
                "quoted_text",
            )
        )
        if not locator:
            outcomes.append(
                {
                    "reason": "locator_missing",
                    "expected_field": expected,
                    "document_id": document_id,
                }
            )
            continue
        outcomes.append(
            {
                "reason": "valid",
                "expected_field": expected,
                "document_id": document_id,
                "reference": reference,
            }
        )
    return outcomes


def collect_regulatory_assertions(context: ValidationContext) -> list[RegulatoryAssertion]:
    """Preserve explicit or field-targeted per-source assertions without text inference."""
    explicit = [
        item.model_copy(
            deep=True,
            update={
                "field_name": canonicalize_evidence_target_field(item.field_name),
            },
        )
        for item in context.regulatory_assertions
    ]
    rules = as_mapping(context.zoning_rules)
    documents = {item.document_id: item for item in context.regulatory_documents}
    assertions: list[RegulatoryAssertion] = list(explicit)
    for reference in collect_evidence_references(context.zoning_rules):
        document_id = str(
            reference.get("document_id")
            or reference.get("source_document_id")
            or ""
        ).strip()
        document = documents.get(document_id)
        for field_name in _target_fields(reference):
            raw_value = rules.get(field_name)
            if raw_value is None and field_name == "story_limit_tiers":
                raw_value = rules.get("story_limit_tiers")
            if raw_value is None:
                continue
            assertions.append(
                RegulatoryAssertion(
                    field_name=field_name,
                    value=raw_value,
                    raw_value=raw_value,
                    source_document_id=document_id,
                    source_section_id=(
                        reference.get("chunk_id")
                        or reference.get("source_section_id")
                        or reference.get("section_title")
                    ),
                    page_number=reference.get("page_number"),
                    document_status=document.status if document else None,
                    official=document.official if document else False,
                    is_official=document.official if document else False,
                    supersedes=list(document.supersedes) if document else [],
                    metadata={"derived_from": "field_targeted_evidence"},
                )
            )
    unique: list[RegulatoryAssertion] = []
    seen: set[tuple[str, str, str | None, str]] = set()
    for assertion in assertions:
        raw_value = assertion.raw_value if assertion.raw_value is not None else assertion.value
        key = (
            canonicalize_evidence_target_field(assertion.field_name),
            assertion.source_document_id,
            assertion.source_section_id,
            repr(raw_value),
        )
        if key not in seen:
            seen.add(key)
            unique.append(assertion)
    return unique
