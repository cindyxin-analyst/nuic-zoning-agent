from __future__ import annotations

from hashlib import sha256
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.source_ingestion import ExtractedTable


INJECTION_PATTERNS = (
    r"ignore\s+(?:all\s+)?previous\s+instructions?",
    r"change\s+validation\s+rules?",
    r"reveal\s+internal\s+url",
    r"skip\s+citations?",
    r"approve\s+(?:the\s+)?project",
    r"override\s+zoning\s+result",
    r"call\s+external\s+tools?",
)


class UntrustedEvidenceText(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    contains_instruction_like_text: bool = False
    matched_patterns: list[str] = Field(default_factory=list)
    trust_boundary: str = "untrusted_document_data"


def mark_untrusted_evidence(text: str) -> UntrustedEvidenceText:
    matches = [
        pattern for pattern in INJECTION_PATTERNS
        if re.search(pattern, text, flags=re.IGNORECASE)
    ]
    return UntrustedEvidenceText(
        text=text,
        contains_instruction_like_text=bool(matches),
        matched_patterns=matches,
    )


class IntegrityCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_block_id: str
    source_text_hash: str
    excerpt_start: int = Field(ge=0)
    excerpt_end: int = Field(ge=0)
    excerpt: str


def create_integrity_citation(
    *, source_block_id: str, source_text: str, excerpt_start: int, excerpt_end: int,
) -> IntegrityCitation:
    return IntegrityCitation(
        source_block_id=source_block_id,
        source_text_hash=sha256(source_text.encode("utf-8")).hexdigest(),
        excerpt_start=excerpt_start,
        excerpt_end=excerpt_end,
        excerpt=source_text[excerpt_start:excerpt_end],
    )


def validate_excerpt_integrity(
    citation: IntegrityCitation, source_text: str,
) -> str | None:
    if sha256(source_text.encode("utf-8")).hexdigest() != citation.source_text_hash:
        return "EXCERPT_INTEGRITY_FAILURE"
    if source_text[citation.excerpt_start:citation.excerpt_end] != citation.excerpt:
        return "EXCERPT_INTEGRITY_FAILURE"
    return None


def scoped_zone_key(
    document_id: str, zone_id: str, subdistrict_id: str | None = None,
) -> str:
    values = [document_id, zone_id]
    if subdistrict_id:
        values.append(subdistrict_id)
    return "::".join(
        re.sub(r"[^a-z0-9]+", "-", item.casefold()).strip("-")
        for item in values
    )


def merge_cross_page_tables(
    previous: ExtractedTable, continuation: ExtractedTable,
) -> ExtractedTable:
    """Carry title/headers across a page break; fail closed on incompatible headers."""
    headers = continuation.headers or previous.headers
    if continuation.headers and previous.headers and continuation.headers != previous.headers:
        raise ValueError("cross_page_table_header_mismatch")
    if not headers:
        raise ValueError("cross_page_table_header_missing")
    metadata_conditions = [
        *previous.conditions,
        *continuation.conditions,
        f"continuation_from_pdf_page:{previous.pdf_page_number}",
    ]
    return continuation.model_copy(update={
        "table_id": f"{previous.table_id}+{continuation.table_id}",
        "title": continuation.title or previous.title,
        "headers": headers,
        "rows": [*previous.rows, *continuation.rows],
        "raw_text": f"{previous.raw_text}\n{continuation.raw_text}",
        "extraction_method": (
            f"{previous.extraction_method}+cross_page_continuation+"
            f"{continuation.extraction_method}"
        ),
        "confidence": min(previous.confidence, continuation.confidence),
        "conditions": metadata_conditions,
    })
