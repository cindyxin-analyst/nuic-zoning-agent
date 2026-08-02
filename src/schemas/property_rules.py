from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.property_question_topics import PropertyQuestionTopic


ResolutionStatus = Literal[
    "verified",
    "conditional",
    "not_regulated",
    "not_separately_regulated",
    "no_requirement",
    "not_applicable",
    "not_detected",
    "unresolved",
    "conflicting",
    "source_retrieval_failed",
]


class SourceCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    document_id: str
    source_title: str
    source_type: Literal["pdf", "municode", "arcgis", "ordinance", "dataset"]
    official_url: str | None = Field(default=None, exclude=True)
    agency: str | None = None
    authority_role: str | None = None
    valid_as_of: date | None = None
    section_path: list[str] = Field(default_factory=list)
    section_identifier: str | None = None
    page_index: int | None = Field(default=None, ge=0)
    pdf_page_number: int | None = Field(default=None, ge=1)
    printed_page_label: str | None = None
    table_title: str | None = None
    excerpt: str = Field(min_length=1)
    retrieved_at: datetime | None = None

    @model_validator(mode="after")
    def validate_locator(self) -> "SourceCitation":
        if self.source_type == "pdf" and self.pdf_page_number is None:
            raise ValueError("PDF citations require a one-based pdf_page_number.")
        if self.source_type == "municode" and not self.section_identifier:
            raise ValueError("Municode citations require a section_identifier.")
        return self


class RuleFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic: PropertyQuestionTopic
    resolution_status: ResolutionStatus
    value: str | int | float | list[Any] | dict[str, Any] | None = None
    unit: str | None = None
    normalized_value: str | int | float | None = None
    conditions: list[str] = Field(default_factory=list)
    exceptions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    controlling_document_id: str
    controlling_section: str | None = None
    citations: list[SourceCitation] = Field(default_factory=list)
    extraction_method: Literal["deterministic", "table", "structured_llm", "spatial_query"]
    confidence: Literal["high", "medium", "low"]

    @model_validator(mode="after")
    def verified_findings_are_cited(self) -> "RuleFinding":
        if self.resolution_status in {"verified", "conditional", "not_regulated", "no_requirement"} and not self.citations:
            raise ValueError(f"{self.resolution_status} findings require supporting citations.")
        return self
