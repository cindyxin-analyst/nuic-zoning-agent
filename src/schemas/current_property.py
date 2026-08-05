from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, computed_field


class PropertyQuestionContext(BaseModel):
    """The single typed projection consumed by every property-answer route."""

    base_zone: str | None = None
    base_zone_name: str | None = None
    redevelopment_plan: Any = None
    overlays: list[Any] = Field(default_factory=list)
    historic_context: Any = None
    applicable_documents: list[dict[str, Any]] = Field(default_factory=list)
    extracted_rules: dict[str, Any] = Field(default_factory=dict)
    parcel_context: dict[str, Any] = Field(default_factory=dict)
    development_analysis: dict[str, Any] | None = None
    development_scenarios: dict[str, Any] = Field(default_factory=dict)
    calculations: dict[str, Any] = Field(default_factory=dict)
    supporting_sources: list[Any] = Field(default_factory=list)
    unresolved_checks: list[str] = Field(default_factory=list)
    lookup_ready: bool = False
    rules_ready: bool = False
    feasibility_ready: bool = False
    normalized_address: str
    raw_zoning_context: dict[str, Any] = Field(default_factory=dict, exclude=True)

    def __getitem__(self, key: str) -> Any:
        """Read-only compatibility for callers migrating from the old dict."""
        if key == "base_zoning":
            return {"zone": self.base_zone, "name": self.base_zone_name}
        return self.as_demo_result()[key]

    def as_demo_result(self) -> dict[str, Any]:
        result = dict(self.raw_zoning_context)
        result["location"] = {
            **(result.get("location") or {}),
            "input_address": self.normalized_address,
            "matched_address": self.normalized_address,
        }
        result["base_zoning"] = {"zone": self.base_zone, "name": self.base_zone_name}
        result["redevelopment_plan"] = self.redevelopment_plan or {"plan": None}
        result["overlays"] = list(self.overlays)
        result["applicable_overlays"] = list(self.overlays)
        result["historic_district"] = self.historic_context
        result["historic_context"] = self.historic_context
        result["applicable_documents"] = list(self.applicable_documents)
        result["verified_rules"] = dict(self.extracted_rules)
        result["parcel"] = dict(self.parcel_context)
        result["development_analysis"] = self.development_analysis
        result["development_scenarios"] = dict(self.development_scenarios)
        result["calculations"] = dict(self.calculations)
        return result


class CurrentPropertyQuestionIntent(str, Enum):
    PROPERTY_LOOKUP = "property_lookup"
    REGULATORY_RULE = "regulatory_rule"
    WHAT_CAN_I_BUILD = "what_can_i_build"
    FEASIBILITY = "feasibility"
    PLANNING_FOLLOWUP = "planning_followup"


class CurrentPropertyAnswer(BaseModel):
    """User-readable answer contract shared by Ask and Inquire."""

    intent: CurrentPropertyQuestionIntent
    headline: str
    direct_answer: str
    verified_facts: list[str] = Field(default_factory=list)
    rules: list[str] = Field(default_factory=list)
    calculations: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    supporting_sources: list[str] = Field(default_factory=list)
    partial: bool = False
    confidence: str = "preliminary"


class CurrentPropertyState(BaseModel):
    """Canonical session snapshot shared by Analyze, Ask, and Inquire."""

    normalized_address: str
    state_schema_version: int = 1
    calculation_input_version: int = 1
    development_options_version: int = 1
    verified_facts_version: int = 1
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
    property_fingerprint: str = ""
    development_analysis_fingerprint: str | None = None
    development_options_fingerprint: str | None = None
    current_scenario_fingerprint: str | None = None
    scenario_input_hash: str | None = None
    calculation_input_hash: str | None = None
    development_options_input_hash: str | None = None
    verified_facts_input_hash: str | None = None
    verified_property_facts: list[dict[str, Any]] = Field(default_factory=list)
    planning_assumptions_fingerprint: str | None = None
    calculations_fingerprint: str | None = None
    conversation_context_fingerprint: str | None = None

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
