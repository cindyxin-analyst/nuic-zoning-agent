from __future__ import annotations
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4
from pydantic import BaseModel, ConfigDict, Field

SkillMode = Literal["disabled", "shadow", "active"]

class RuntimeSkillMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skill_id: str
    version: str
    status: Literal["active", "disabled"]
    allow_implicit_invocation: bool
    implementation_binding: str
    depends_on: list[str] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)

class RuntimeSkill(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    description: str
    metadata: RuntimeSkillMetadata
    root_name: str
    validation_status: Literal["valid", "invalid"] = "valid"
    validation_errors: list[str] = Field(default_factory=list)

class SkillRoute(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selected_skill: str | None = None
    routing_basis: str
    confidence: Literal["high", "medium", "low"] = "high"

class SkillPlanStep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skill_name: str
    prerequisite_only: bool = False
    status: Literal["pending", "blocked"] = "pending"
    reason: str

class SkillPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: SkillRoute
    steps: list[SkillPlanStep]
    blocked_reason: str | None = None

class SkillTraceStep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skill_name: str
    skill_version: str
    logical_tool: str
    actual_binding: str
    started_at: datetime
    finished_at: datetime
    duration_ms: float
    status: Literal["completed", "failed", "blocked"]
    warning_codes: list[str] = Field(default_factory=list)
    error_code: str | None = None

class SkillExecutionTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str = Field(default_factory=lambda: uuid4().hex)
    mode: SkillMode
    selected_skills: list[str]
    skill_versions: dict[str, str]
    routing_basis: str
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime | None = None
    steps: list[SkillTraceStep] = Field(default_factory=list)
    document_versions: list[str] = Field(default_factory=list)
    validated_assertion_ids: list[str] = Field(default_factory=list)
    calculator_version: str | None = None
    approval_path_version: str | None = None
    scenario_version: str | None = None
    warning_codes: list[str] = Field(default_factory=list)
    error_codes: list[str] = Field(default_factory=list)
    result_status: str = "pending"

class SkillExecutionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["completed", "partial", "failed", "shadow"]
    outputs: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    trace: SkillExecutionTrace
