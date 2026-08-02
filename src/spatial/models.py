from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.property_rules import SourceCitation
from src.spatial_source_registry import SpatialSourceRecord


class SpatialFeatureMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    feature_id: str
    geometry: dict
    street_name: str | None = None
    source_id: str
    source_crs: str
    qa_status: Literal["verified", "review_required"]


class StreetGeometryResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["resolved", "partially_resolved", "not_available", "query_failed"]
    street_centerlines: list[SpatialFeatureMatch] = Field(default_factory=list)
    row_geometries: list[SpatialFeatureMatch] = Field(default_factory=list)
    curb_lines: list[SpatialFeatureMatch] = Field(default_factory=list)
    source_records: list[SpatialSourceRecord] = Field(default_factory=list)
    queried_at: datetime
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class ParcelFrontage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    frontage_id: str
    geometry: dict
    length_ft: float
    street_name: str | None = None
    normalized_street_name: str | None = None
    street_feature_id: str | None = None
    frontage_type: Literal["primary", "secondary", "additional", "unclassified"] = "unclassified"
    adjacency_status: Literal["verified", "probable", "unresolved"]
    row_adjacency_length_ft: float | None = None
    curb_geometry_available: bool = False
    source_ids: list[str] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"]
    warnings: list[str] = Field(default_factory=list)


class LotClassification(str, Enum):
    INTERIOR = "interior"
    CORNER = "corner"
    THROUGH = "through"
    CORNER_THROUGH = "corner_through"
    MULTIPLE_FRONTAGE = "multiple_frontage"
    UNRESOLVED = "unresolved"


class LotClassificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    classification: LotClassification
    frontages: list[ParcelFrontage]
    street_count: int
    intersecting_street_pairs: list[list[str]] = Field(default_factory=list)
    opposite_frontage_pairs: list[list[str]] = Field(default_factory=list)
    controlling_definition: str
    definition_source: SourceCitation
    classification_method: str
    confidence: Literal["high", "medium", "low"]
    conditions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CurbDistanceSample(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sample_id: str
    frontage_position_ratio: float
    property_point: tuple[float, float]
    curb_point: tuple[float, float]
    distance_ft: float
    measurement_angle_deg: float | None = None
    valid: bool
    invalid_reason: str | None = None


class CurbDistanceResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    frontage_id: str
    status: Literal["resolved", "partially_resolved", "unresolved"]
    samples: list[CurbDistanceSample] = Field(default_factory=list)
    minimum_valid_distance_ft: float | None = None
    maximum_valid_distance_ft: float | None = None
    median_distance_ft: float | None = None
    controlling_distance_ft: float | None = None
    measurement_method: str
    source_ids: list[str] = Field(default_factory=list)
    confidence: str
    warnings: list[str] = Field(default_factory=list)


class CalculationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    value: Any | None = None
    unit: str | None = None
    source_ids: list[str] = Field(default_factory=list)


class FrontSetbackResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    frontage_id: str
    street_name: str | None = None
    status: Literal["verified", "conditional", "unresolved"]
    required_facade_to_curb_width_ft: float | None = None
    controlling_curb_to_property_line_distance_ft: float | None = None
    required_property_line_setback_ft: float | None = None
    formula: str = "max(0, required facade-to-curb width - existing curb-to-property-line width)"
    inputs: list[CalculationInput] = Field(default_factory=list)
    method_metadata: dict = Field(default_factory=dict)
    citations: list[SourceCitation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
