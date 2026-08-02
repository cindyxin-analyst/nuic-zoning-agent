from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DocumentSearchStatus = Literal[
    "Results Found",
    "No Matches",
    "Invalid Query",
    "Document Not Indexed",
    "Document Unavailable",
    "Partial Results",
    "Search Failed",
]


class DocumentPageSearchHit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    page_number: int
    match_count: int
    snippet: str
    matched_terms: list[str] = Field(default_factory=list)
    chunk_ids: list[str] = Field(default_factory=list)
    relevance_score: float | None = None


class DocumentSearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    query: str
    total_matches: int = 0
    matched_pages: list[int] = Field(default_factory=list)
    page_hits: list[DocumentPageSearchHit] = Field(default_factory=list)
    search_status: DocumentSearchStatus
    warnings: list[str] = Field(default_factory=list)
