from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any


class SemanticSupportMismatch(ValueError):
    pass


def validate_structured_rule_support(
    *,
    finding_topic: str,
    finding_value: Any,
    finding_unit: str | None,
    source_rule: dict[str, Any],
    source_chunk: dict[str, Any],
) -> None:
    """Deterministically bind topic/value/unit and immutable source metadata."""
    if source_rule.get("topic") != finding_topic:
        raise SemanticSupportMismatch("source index cannot support an unrelated topic")
    if source_rule.get("source_index") != source_chunk.get("chunk_id"):
        raise SemanticSupportMismatch("structured rule is not bound to the cited chunk")
    for key in ("document_id", "section_id"):
        if source_rule.get(key) != source_chunk.get(key):
            raise SemanticSupportMismatch(f"{key} does not come from chunk metadata")
    source_page = source_chunk.get("page_number", source_chunk.get("page"))
    if source_rule.get("page_number") != source_page:
        raise SemanticSupportMismatch("page number does not come from chunk metadata")
    if finding_unit and source_rule.get("unit") and finding_unit.casefold() != str(source_rule["unit"]).casefold():
        raise SemanticSupportMismatch("finding unit differs from the extracted source rule")
    try:
        finding_number = Decimal(str(finding_value))
        source_number = Decimal(str(source_rule.get("value")))
    except (InvalidOperation, TypeError):
        if finding_value != source_rule.get("value"):
            raise SemanticSupportMismatch("finding value differs from the extracted source rule")
    else:
        if finding_number != source_number:
            raise SemanticSupportMismatch("finding value differs from the extracted source rule")
