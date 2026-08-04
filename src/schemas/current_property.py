from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field, computed_field


class CurrentPropertyState(BaseModel):
    """Canonical session snapshot shared by Analyze, Ask, and Inquire."""

    normalized_address: str
    property_record: dict[str, Any] = Field(default_factory=dict)
    parcel_context: dict[str, Any] = Field(default_factory=dict)
    property_context: dict[str, Any] = Field(default_factory=dict)
    raw_zoning_context: dict[str, Any] = Field(default_factory=dict)
    base_zoning: dict[str, Any] = Field(default_factory=dict)
    redevelopment_plan: dict[str, Any] = Field(default_factory=dict)
    applicable_overlays: list[str] = Field(default_factory=list)
    historic_context: Any = None
    applicable_documents: list[dict[str, Any]] = Field(default_factory=list)
    extracted_rules: dict[str, Any] = Field(default_factory=dict)
    development_analysis: dict[str, Any] | None = None
    development_scenarios: dict[str, Any] = Field(default_factory=dict)
    unresolved_checks: list[str] = Field(default_factory=list)
    missing_rule_inputs: list[str] = Field(default_factory=list)
    missing_feasibility_inputs: list[str] = Field(default_factory=list)
    lookup_ready: bool = False
    rules_ready: bool = False
    feasibility_ready: bool = False
    resolved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @computed_field
    @property
    def zoning_context(self) -> dict[str, Any]:
        """Compatibility alias; raw_zoning_context is the canonical field."""
        return self.raw_zoning_context

    @computed_field
    @property
    def raw_resolved_zoning_context(self) -> dict[str, Any]:
        """Compatibility alias for sessions created before state unification."""
        return self.raw_zoning_context
