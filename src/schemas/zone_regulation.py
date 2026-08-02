from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.property_rules import RuleFinding


class DocumentIndexStatus(str, Enum):
    HEALTHY = "healthy"
    NOT_INDEXED = "not_indexed"
    STALE = "stale"
    INCOMPLETE = "incomplete"
    RETRIEVAL_FAILED = "retrieval_failed"


class DocumentIndexHealth(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    canonical_title: str
    official_url: str | None = None
    content_hash: str | None = None
    indexed_content_hash: str | None = None
    page_count: int = 0
    indexed_page_count: int = 0
    chunk_count: int = 0
    table_count: int = 0
    section_count: int = 0
    indexed_at: datetime | None = None
    current_as_of: str | None = None
    status: DocumentIndexStatus
    diagnostics: list[str] = Field(default_factory=list)


class ZoneRegulationBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    document_title: str
    official_url: str | None = None
    zone_id: str
    zone_name: str
    controlling_plan_metadata: dict[str, Any] = Field(default_factory=dict)
    zone_chunks: list[dict[str, Any]] = Field(default_factory=list)
    general_chunks: list[dict[str, Any]] = Field(default_factory=list)
    parking_chunks: list[dict[str, Any]] = Field(default_factory=list)
    procedure_chunks: list[dict[str, Any]] = Field(default_factory=list)
    tables: list[dict[str, Any]] = Field(default_factory=list)
    pages_retrieved: list[int] = Field(default_factory=list)
    section_ids: list[str] = Field(default_factory=list)
    index_health: DocumentIndexHealth


class ZoneRuleSet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    zone_id: str
    findings: list[RuleFinding] = Field(default_factory=list)


class PipelineAuditTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str
    normalized_topics: list[str] = Field(default_factory=list)
    property_id: str | None = None
    parcel_facts: dict[str, Any] = Field(default_factory=dict)
    applicable_documents: list[str] = Field(default_factory=list)
    controlling_document: str | None = None
    document_checksum: str | None = None
    indexed_checksum: str | None = None
    index_health: str | None = None
    section_aliases_attempted: list[str] = Field(default_factory=list)
    sections_found: list[str] = Field(default_factory=list)
    pages_retrieved: list[int] = Field(default_factory=list)
    tables_retrieved: list[str] = Field(default_factory=list)
    candidate_findings: list[str] = Field(default_factory=list)
    rejected_findings: list[str] = Field(default_factory=list)
    rejection_reasons: list[str] = Field(default_factory=list)
    final_topic_statuses: dict[str, str] = Field(default_factory=dict)
    calculation_dependencies: list[str] = Field(default_factory=list)
    citation_propagation: dict[str, list[str]] = Field(default_factory=dict)


class TopicValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: str
    status: str
    accepted_findings: list[RuleFinding] = Field(default_factory=list)
    rejected_findings: list[RuleFinding] = Field(default_factory=list)
    rejection_reasons: list[str] = Field(default_factory=list)
    controlling_sources: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class PropertyValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic_results: dict[str, TopicValidationResult] = Field(default_factory=dict)
    global_critical_failures: list[str] = Field(default_factory=list)
    non_blocking_warnings: list[str] = Field(default_factory=list)
    overall_status: str
