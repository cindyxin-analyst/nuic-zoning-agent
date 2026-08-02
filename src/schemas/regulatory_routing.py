from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.development_analysis import PropertySummary


class ZoneIntersection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    zone_code: str | None = None
    zone_name: str | None = None
    source_feature_id: str
    intersection_area: float | None = None
    intersection_share: float | None = None


class BaseZoningResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    zone_code: str | None = None
    zone_name: str | None = None
    query_status: Literal[
        "resolved",
        "split_zone",
        "not_separately_mapped",
        "no_intersection",
        "query_failed",
    ]
    source_layer: str
    source_feature_ids: list[str] = Field(default_factory=list)
    raw_attributes: list[dict[str, Any]] = Field(default_factory=list)
    intersections: list[ZoneIntersection] = Field(default_factory=list)
    warning: str | None = None


class SpatialRestrictionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    restriction_type: Literal["historic", "overlay"]
    status: "SpatialQueryStatus"
    query_succeeded: bool
    feature_count: int = Field(ge=0)
    intersecting_features: list["SpatialFeatureMatch"] = Field(default_factory=list)
    source_layer: str
    source_layer_url_internal: str | None = Field(default=None, exclude=True)
    queried_at: datetime
    error_type: str | None = None
    error_message: str | None = None

    @property
    def names(self) -> list[str]:
        return [item.name for item in self.intersecting_features if item.name]

    @property
    def warning(self) -> str | None:
        return self.error_message


class SpatialQueryStatus(str, Enum):
    INTERSECTED = "intersected"
    NOT_DETECTED = "not_detected"
    QUERY_FAILED = "query_failed"
    NOT_QUERIED = "not_queried"


class SpatialFeatureMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feature_id: str
    name: str | None = None
    raw_attributes: dict[str, Any] = Field(default_factory=dict)


class RegulatoryRoute(str, Enum):
    REDEVELOPMENT_PLAN = "redevelopment_plan"
    BASE_ZONING_LDO = "base_zoning_ldo"
    UNRESOLVED = "unresolved"


class RegulatoryRouteDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route_type: RegulatoryRoute
    reason: str
    base_zoning: BaseZoningResult
    redevelopment_query_status: Literal[
        "resolved", "not_detected", "query_failed", "unresolved"
    ]
    controlling_redevelopment_plan: str | None = None
    controlling_subdistrict: str | None = None


class MunicodeSupportingSourceView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_number: int = Field(ge=1)
    document: str
    locator: str
    source_role: str
    chapter: str
    article: str | None = None
    section_identifier: str
    heading: str
    subsection_path: list[str] = Field(default_factory=list)
    full_applicable_text: str
    relevant_excerpt: str | None = None
    topics_supported: list[str] = Field(default_factory=list)


class BaseZoningNarrativeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route_type: Literal["base_zoning_ldo"] = "base_zoning_ldo"
    address: str
    normalized_address: str
    parcel_summary: PropertySummary
    base_zoning: BaseZoningResult
    historic_result: SpatialRestrictionResult
    overlay_result: SpatialRestrictionResult
    controlling_source: str
    analysis: str
    supporting_sources: list[MunicodeSupportingSourceView]
    warnings: list[str] = Field(default_factory=list)
    audit_metadata: dict[str, Any] = Field(default_factory=dict)


class InternalSourceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    official_url: str
    checksum: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    retrieved_at: datetime | None = None


class SupportingSourceView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_number: int = Field(ge=1)
    document: str
    locator: str
    source_role: str
    pdf_page_number: int | None = None
    printed_page_label: str | None = None
    table_title: str | None = None
    relevant_excerpt: str
    topics_supported: list[str] = Field(default_factory=list)
