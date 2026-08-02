from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ListSemantics(str, Enum):
    SET = "set"
    ORDERED = "ordered"
    UNKNOWN = "unknown"


class RegulatoryAssertion(BaseModel):
    """A field-specific regulatory claim preserved with its structured provenance."""

    model_config = ConfigDict(extra="forbid")

    field_name: str
    value: Any = None
    raw_value: Any = None
    canonical_value: Any | None = None
    # None is the backward-compatible state for artifacts created before list
    # semantics existed. Explicit UNKNOWN is fail-closed.
    list_semantics: ListSemantics | None = None
    source_document_id: str
    source_section_id: str | None = None
    source_chunk_id: str | None = None
    page_number: int | None = None
    section_title: str | None = None
    quoted_text: str | None = None
    document_effective_date: str | None = None
    document_status: str | None = None
    regulatory_scope: str | None = None
    standard_kind: str | None = None
    official: bool = True
    is_official: bool | None = None
    supersedes: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    # Phase 23 normalized lineage. Legacy locator fields above remain supported.
    source_page: int | None = None
    source_section: str | None = None
    source_text_excerpt: str | None = None
    authority_level: str | None = None
    effective_date: str | None = None
    valid_as_of: str | None = None
    spatial_scope: str | None = None
    rule_status: str = "current"
    superseded_rule_id: str | None = None
    amendment_document_id: str | None = None
