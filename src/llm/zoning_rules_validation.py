from __future__ import annotations

import re

from src.llm.evidence_grounding_validation import supporting_text_is_grounded
from src.schemas.evidence_package import EvidencePackage
from src.schemas.zoning_rules import ZoningRules


class ZoningRulesGroundingError(ValueError):
    """Raised when rule-source metadata or quoted text is not authoritative."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("ZoningRules grounding failed:\n- " + "\n- ".join(errors))


def _normalize_metadata(value: str | None) -> str | None:
    if value is None:
        return None
    return re.sub(r"\s+", " ", value).strip().casefold()


def validate_zoning_rules_against_evidence_package(
    rules: ZoningRules,
    *,
    package: EvidencePackage,
) -> None:
    """Validate every returned source against its exact Phase 6 chunk."""

    errors: list[str] = []
    chunk_map = package.chunk_map
    for source_index, source in enumerate(rules.source_sections):
        label = f"source_sections[{source_index}]"
        chunk = chunk_map.get(source.chunk_id)
        if chunk is None:
            errors.append(f"{label} references unknown chunk_id {source.chunk_id!r}.")
            continue
        if source.document_id != chunk.document_id:
            errors.append(
                f"{label} document_id does not match chunk {source.chunk_id!r}."
            )
        if _normalize_metadata(source.document_title) != _normalize_metadata(
            chunk.document_title
        ):
            errors.append(
                f"{label} document_title does not match chunk {source.chunk_id!r}."
            )
        if _normalize_metadata(source.section_title) != _normalize_metadata(
            chunk.section_title
        ):
            errors.append(
                f"{label} section_title does not match chunk {source.chunk_id!r}."
            )
        if source.page_number != chunk.page_number:
            errors.append(
                f"{label} page_number does not match chunk {source.chunk_id!r}."
            )
        if not supporting_text_is_grounded(source.supporting_text, chunk.text):
            errors.append(
                f"{label} supporting_text is not present in chunk "
                f"{source.chunk_id!r}."
            )
    if errors:
        raise ZoningRulesGroundingError(errors)
