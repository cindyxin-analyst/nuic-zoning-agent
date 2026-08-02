from __future__ import annotations

from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class DocumentType(str, Enum):
    REDEVELOPMENT_PLAN = "redevelopment_plan"
    REDEVELOPMENT_PLAN_AMENDMENT = "redevelopment_plan_amendment"
    BASE_ZONING_ORDINANCE = "base_zoning_ordinance"
    HISTORIC_DISTRICT_REGULATION = "historic_district_regulation"
    OVERLAY_REGULATION = "overlay_regulation"
    OFFICIAL_MAP = "official_map"


class RegulatoryDocument(BaseModel):
    """Version-aware regulatory document metadata.

    Defaults intentionally preserve records written before Phase 23.
    """

    model_config = ConfigDict(extra="allow")

    document_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    document_type: str = Field(min_length=1)
    jurisdiction: str = ""
    authority_level: str = ""
    adoption_date: date | None = None
    effective_date: date | None = None
    valid_from: date | None = None
    valid_to: date | None = None
    ordinance_number: str | None = None
    resolution_number: str | None = None
    parent_document_id: str | None = None
    amends_document_ids: list[str] = Field(default_factory=list)
    supersedes_document_ids: list[str] = Field(default_factory=list)
    superseded_by_document_ids: list[str] = Field(default_factory=list)
    spatial_scope_type: str | None = None
    spatial_scope_value: str | None = None
    official_source_url: str | None = None
    retrieval_method: str = "legacy_registry"
    content_hash: str | None = None
    last_checked_at: datetime | None = None
    is_current: bool = True
    currency_status: str = "not_checked"


class ApplicableDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(min_length=1)
    document_type: DocumentType
    title: str = Field(min_length=1)
    applicability: str = Field(min_length=1)
    priority: int = Field(ge=1)
    source_role: str = Field(min_length=1)
    text_retrieval_available: bool = False
    source_url: str | None = None
    source_format: str | None = None
    local_path: str | None = None
    applicable_sections: list[str] = Field(default_factory=list)
    status: str | None = None
    legal_status: str | None = None
    amends_document_id: str | None = None
    amendment_relationship_status: str | None = None
    affected_sections: list[str] = Field(default_factory=list)
    affected_zones: list[str] = Field(default_factory=list)
    currency: dict = Field(default_factory=dict)
    classification: dict = Field(default_factory=dict)


class BaseZoningDocumentContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    zone: str
    name: str | None = None


class RedevelopmentPlanDocumentContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    internal_zone: str | None = None


class ApplicableDocumentResolution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address: str
    base_zoning: BaseZoningDocumentContext | None = None
    redevelopment_plan: RedevelopmentPlanDocumentContext | None = None
    historic_district: str | None = None
    overlays: list[str] = Field(default_factory=list)
    applicable_documents: list[ApplicableDocument] = Field(min_length=1)
    unresolved_contexts: list[str] = Field(default_factory=list)
    unavailable_for_text_retrieval: list[str] = Field(default_factory=list)
