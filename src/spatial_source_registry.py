from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.property_rules import SourceCitation

DEFAULT_REGISTRY = Path(__file__).resolve().parents[1] / "data" / "spatial_sources" / "jersey_city_spatial_sources.json"


class SpatialSourceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    title: str
    source_type: Literal["official_arcgis", "official_open_data", "official_pdf_map", "derived_from_official_source"]
    controlling_authority: str
    internal_url: str | None = None
    geometry_type: str
    native_crs: str | None = None
    target_crs: str
    current_as_of: str | None = None
    checksum: str | None = None
    retrieved_at: datetime | None = None
    allowed_uses: list[str] = Field(default_factory=list)
    source_priority: int
    qa_status: Literal["verified", "review_required", "unavailable"]
    citations: list[SourceCitation] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


def load_spatial_source_registry(path: str | Path = DEFAULT_REGISTRY) -> list[SpatialSourceRecord]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    records = [SpatialSourceRecord.model_validate(item) for item in payload["sources"]]
    ids = [item.source_id for item in records]
    if len(ids) != len(set(ids)):
        raise ValueError("Spatial source IDs must be unique")
    return records
