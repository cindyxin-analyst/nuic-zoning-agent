from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class AssumptionReadiness(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    active_profile_id: str | None = None
    planning_inputs_complete: bool
    market_inputs_complete: bool
    cost_inputs_complete: bool
    financial_inputs_complete: bool
    required_missing_fields: list[str] = Field(default_factory=list)
    optional_missing_fields: list[str] = Field(default_factory=list)
    calculable_outputs: list[str] = Field(default_factory=list)
    blocked_outputs: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
