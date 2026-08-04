from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class CurrentPropertyState(BaseModel):
    """Canonical session snapshot shared by Analyze, Ask, and Inquire."""

    normalized_address: str
    property_record: dict[str, Any] = Field(default_factory=dict)
    parcel_context: dict[str, Any] = Field(default_factory=dict)
    property_context: dict[str, Any] = Field(default_factory=dict)
    zoning_context: dict[str, Any]
    base_zoning: dict[str, Any] = Field(default_factory=dict)
    redevelopment_plan: dict[str, Any] = Field(default_factory=dict)
    applicable_overlays: list[str] = Field(default_factory=list)
    historic_context: Any = None
    applicable_documents: list[dict[str, Any]] = Field(default_factory=list)
    development_analysis: dict[str, Any] | None = None
    unresolved_checks: list[str] = Field(default_factory=list)
    raw_resolved_zoning_context: dict[str, Any] = Field(default_factory=dict)
    lookup_ready: bool = False
    rules_ready: bool = False
    feasibility_ready: bool = False
    resolved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
