from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.schemas.approval_path import BuildingCodeAssumptions
from src.schemas.financial import CostAssumptions, MarketAssumptions
from src.schemas.property_rules import SourceCitation
from src.schemas.property_answer_payload import PropertyAnswerPayload


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ScenarioAssumptionOverrides(BaseModel):
    model_config = ConfigDict(extra="forbid")
    planning_efficiency: Decimal | None = None
    average_unit_size_sqft: Decimal | None = None
    unit_mix_percent: dict[str, Decimal] | None = None
    explicit_unit_counts: dict[str, int] | None = None
    ground_floor_retail_sqft: Decimal | None = None
    commercial_area_sqft: Decimal | None = None
    courtyard_area_sqft: Decimal | None = None
    courtyard_width_ft: Decimal | None = None
    preferred_building_depth_ft: Decimal | None = None
    preferred_story_count: int | None = None
    affordable_unit_pct: Decimal | None = Field(default=None, ge=0, le=1)


class DevelopmentAssumptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assumption_set_id: str
    version: int = Field(default=1, ge=1)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    planning_efficiency: Decimal | None = None
    average_unit_size_sqft: Decimal | None = None
    unit_mix_percent: dict[str, Decimal] = Field(default_factory=dict)
    explicit_unit_counts: dict[str, int] | None = None
    parking_spaces_per_unit: Decimal | None = None
    ground_floor_retail_sqft: Decimal | None = None
    commercial_area_sqft: Decimal | None = None
    parking_income_spaces: int | None = None
    market_assumptions: MarketAssumptions | None = None
    cost_assumptions: CostAssumptions | None = None
    building_code_assumptions: BuildingCodeAssumptions | None = None
    target_yield: Decimal | None = None
    courtyard_area_sqft: Decimal | None = None
    courtyard_width_ft: Decimal | None = None
    open_space_allocation_sqft: Decimal | None = None
    preferred_building_depth_ft: Decimal | None = None
    preferred_story_count: int | None = None
    affordable_unit_pct: Decimal | None = Field(default=None, ge=0, le=1)
    preferred_ground_footprint_sqft: Decimal | None = None
    accessory_structure_area_sqft: Decimal | None = None
    massing_display_mode: Literal["2D", "3D"] = "2D"
    scenario_specific_overrides: dict[str, ScenarioAssumptionOverrides] = Field(default_factory=dict)
    source_type: Literal[
        "System Default", "Administrator Planning Assumption",
        "User-Provided Planning Assumption", "Imported Assumption Set",
    ] = "System Default"
    source_notes: list[str] = Field(default_factory=list)


FollowUpIntentType = Literal[
    "Change Assumption", "Change Multiple Assumptions", "Compare Scenarios",
    "Compare With Previous Version", "Explain Calculation", "Explain Rule",
    "Explain Risk", "Explain Approval Path", "Ask About Precedent",
    "Ask About Environmental Constraint", "Ask About Missing Information",
    "Undo Last Change", "Reset Assumptions", "Restore Version",
    "Show Current Assumptions", "Show Verified Facts", "Show Change History",
    "New Property Search", "Unsupported Change", "Ambiguous Request",
    "General Property Follow-up",
]


class FollowUpIntent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent_type: FollowUpIntentType
    question_scope: str = "property"
    requested_changes: dict[str, Any] = Field(default_factory=dict)
    requested_scenario_ids: list[str] = Field(default_factory=list)
    requires_property_reload: bool = False
    requires_document_retrieval: bool = False
    requires_precedent_search: bool = False
    requires_environmental_query: bool = False
    requires_scenario_recalculation: bool = False
    requires_financial_recalculation: bool = False
    requires_approval_path_recalculation: bool = False
    requires_comparison: bool = False
    requires_explanation: bool = False
    referenced_calculation_id: str | None = None
    referenced_history_version: int | None = None
    confidence: Literal["high", "medium", "low"] = "high"
    ambiguities: list[str] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)


class AssumptionPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    patch_id: str
    requested_changes: dict[str, Any]
    accepted_changes: dict[str, Any] = Field(default_factory=dict)
    rejected_changes: dict[str, str] = Field(default_factory=dict)
    previous_values: dict[str, Any] = Field(default_factory=dict)
    updated_values: dict[str, Any] = Field(default_factory=dict)
    validation_status: Literal["Valid", "Invalid", "Partially Valid"]
    validation_errors: list[str] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    affected_calculators: list[str] = Field(default_factory=list)
    requires_full_reanalysis: bool = False
    created_at: datetime = Field(default_factory=utcnow)
    source_message_id: str | None = None


class ScenarioVersion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version_id: str
    version_number: int = Field(ge=1)
    parent_version_id: str | None = None
    property_fingerprint: str
    verified_facts_fingerprint: str
    regulatory_fingerprint: str
    assumption_set_id: str
    assumption_hash: str
    assumptions: DevelopmentAssumptions
    scenario_results: dict[str, Any] = Field(default_factory=dict)
    financial_results: dict[str, Any] = Field(default_factory=dict)
    approval_path_results: dict[str, Any] = Field(default_factory=dict)
    change_summary: str
    changed_fields: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utcnow)
    created_by: str
    source_message_id: str | None = None
    calculation_version: str = "phase28-v1"


class PropertyConversationState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: str
    session_id: str
    analysis_id: str
    current_address: str
    property_context: dict[str, Any] = Field(default_factory=dict)
    zoning_context: dict[str, Any] = Field(default_factory=dict)
    applicable_document_ids: list[str] = Field(default_factory=list)
    verified_rules: dict[str, Any] = Field(default_factory=dict)
    environmental_constraints: Any | None = None
    planning_precedents: list[Any] = Field(default_factory=list)
    precedent_summary: Any | None = None
    current_assumptions: DevelopmentAssumptions
    baseline_assumptions: DevelopmentAssumptions
    current_scenarios: dict[str, Any] = Field(default_factory=dict)
    current_financial_results: dict[str, Any] = Field(default_factory=dict)
    current_approval_paths: dict[str, Any] = Field(default_factory=dict)
    baseline_scenarios: dict[str, Any] = Field(default_factory=dict)
    scenario_versions: list[ScenarioVersion] = Field(default_factory=list)
    archived_version_summaries: list[dict[str, Any]] = Field(default_factory=list)
    current_version_id: str
    baseline_version_id: str
    chat_history: list[dict[str, Any]] = Field(default_factory=list)
    calculation_registry: dict[str, Any] = Field(default_factory=dict)
    baseline_development_analysis: dict[str, Any] = Field(default_factory=dict)
    current_development_analysis: dict[str, Any] = Field(default_factory=dict)
    last_successful_recalculation: datetime | None = None
    warnings: list[str] = Field(default_factory=list)
    restart_persistence_status: str = "in_memory_only"


class RecalculationPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    changed_fields: list[str]
    dirty_nodes: list[str]
    calculators_to_run: list[str]
    calculators_to_skip: list[str]
    retrieval_steps_to_run: list[str]
    retrieval_steps_to_skip: list[str]
    preserved_verified_facts: list[str]
    preserved_external_results: list[str]
    reasoning_summary: str
    validation_status: str


class RecalculationDiff(BaseModel):
    model_config = ConfigDict(extra="forbid")
    changed_assumptions: dict[str, dict[str, Any]] = Field(default_factory=dict)
    unchanged_assumptions: list[str] = Field(default_factory=list)
    changed_outputs: dict[str, dict[str, Any]] = Field(default_factory=dict)
    unchanged_verified_facts: dict[str, Any] = Field(default_factory=dict)
    new_warnings: list[str] = Field(default_factory=list)
    resolved_warnings: list[str] = Field(default_factory=list)
    scenario_differences: dict[str, Any] = Field(default_factory=dict)
    financial_differences: dict[str, Any] = Field(default_factory=dict)
    approval_path_differences: dict[str, Any] = Field(default_factory=dict)
    missing_information_changes: dict[str, Any] = Field(default_factory=dict)
    source_changes: list[str] = Field(default_factory=list)


class PropertyFollowUpResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: FollowUpIntent
    answer: str
    assumption_patch: AssumptionPatch | None = None
    recalculation_plan: RecalculationPlan | None = None
    recalculation_diff: RecalculationDiff | None = None
    current_version_id: str | None = None
    comparison_result: dict[str, Any] | None = None
    supporting_sources: list[SourceCitation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    clarification_required: str | None = None
    answer_payload: PropertyAnswerPayload | None = None
    response_status: Literal[
        "Answered", "Recalculated", "Clarification Required", "Invalid Assumption",
        "Unsupported Change", "Requires New Property Analysis", "Partially Answered",
        "Failed Closed",
    ]


class NumericRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    minimum: Decimal
    maximum: Decimal
    unit: str
    basis: str
    status: str


class CalculationExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    result: str
    basis: str


class PropertyOptionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    option_id: str
    title: str
    capacity: str
    approval_complexity: str
    planning_value: str | None = None


class PropertySolutionAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    direct_answer: str
    current_property_findings: list[str] = Field(default_factory=list)
    calculations: list[CalculationExplanation] = Field(default_factory=list)
    options: list[PropertyOptionSummary] = Field(default_factory=list)
    recommendation: str | None = None
    approval_implications: list[str] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    supporting_sources: list[SourceCitation] = Field(default_factory=list)
    status: Literal[
        "Answered", "Answered With Calculation", "Partially Answered",
        "Clarification Required", "Requires Review",
    ]
