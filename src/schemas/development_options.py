from __future__ import annotations

from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.schemas.development_scenario import (
    DevelopmentScenarioAssumptions,
    DevelopmentScenarioResult,
    ScenarioEvidenceReference,
)
from src.schemas.financial import AffordableHousingResult, FinancialRiskItem


class DevelopmentOptionStatus(str, Enum):
    BY_RIGHT = "by_right"
    POTENTIALLY_PERMITTED = "potentially_permitted"
    REQUIRES_VERIFICATION = "requires_verification"
    VARIANCE_LIKELY = "variance_likely"
    UNSUPPORTED_NOT_RECOMMENDED = "unsupported_not_recommended"


class DevelopmentOptionType(str, Enum):
    CONSERVATIVE = "conservative"
    MAXIMUM_BY_RIGHT = "maximum_by_right"
    UPSIDE = "upside"


class UpsideLegalPathwayStatus(str, Enum):
    VERIFIED = "verified"
    POTENTIAL = "potential"
    NOT_IDENTIFIED = "not_identified"
    CONFLICT = "conflict"


class DevelopmentOptionPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    option_type: DevelopmentOptionType
    story_strategy: str
    planning_efficiency_low_pct: Decimal
    planning_efficiency_high_pct: Decimal
    average_unit_size_low_sqft: Decimal
    average_unit_size_high_sqft: Decimal
    footprint_factor_low_pct: Decimal | None = None
    footprint_factor_high_pct: Decimal | None = None
    parking_spaces_per_unit: Decimal | None = None
    floor_to_floor_height_ft: Decimal | None = None
    allow_verified_maximum_stories: bool
    allow_exceed_verified_stories: bool
    requires_legal_pathway_for_extra_intensity: bool


class DevelopmentOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    option_id: str
    option_type: DevelopmentOptionType
    title: str
    subtitle: str | None = None
    status: DevelopmentOptionStatus
    assumptions: DevelopmentScenarioAssumptions
    lower_result: DevelopmentScenarioResult | None = None
    upper_result: DevelopmentScenarioResult | None = None
    representative_result: DevelopmentScenarioResult | None = None
    story_range: tuple[int, int] | None = None
    footprint_range_sqft: tuple[Decimal, Decimal] | None = None
    gross_floor_area_range_sqft: tuple[Decimal, Decimal] | None = None
    net_residential_area_range_sqft: tuple[Decimal, Decimal] | None = None
    unit_range: tuple[int, int] | None = None
    parking_range: tuple[int, int] | None = None
    average_unit_size_range_sqft: tuple[Decimal, Decimal] | None = None
    approval_risk: Literal["lower", "moderate", "higher", "very_high"]
    verified_inputs: list[str] = Field(default_factory=list)
    assumptions_used: list[str] = Field(default_factory=list)
    controlling_constraints: list[str] = Field(default_factory=list)
    unresolved_items: list[str] = Field(default_factory=list)
    exceeds_verified_limits: list[str] = Field(default_factory=list)
    required_reviews: list[str] = Field(default_factory=list)
    rationale: list[str] = Field(default_factory=list)
    recommendation_notes: list[str] = Field(default_factory=list)
    legal_pathway: str | None = None
    legal_pathway_status: UpsideLegalPathwayStatus = (
        UpsideLegalPathwayStatus.NOT_IDENTIFIED
    )
    legal_pathway_source_refs: list[ScenarioEvidenceReference] = Field(
        default_factory=list
    )
    source_refs: list[ScenarioEvidenceReference] = Field(default_factory=list)
    recommended: bool = False
    comparable_precedent_case_ids: list[str] = Field(default_factory=list)
    precedent_risk: str | None = None
    precedent_support_summary: str | None = None
    precedent_material_differences: list[str] = Field(default_factory=list)
    common_approval_conditions: list[str] = Field(default_factory=list)
    precedent_data_limitations: list[str] = Field(default_factory=list)
    approval_path_type: str | None = None
    agency_reviews: list[str] = Field(default_factory=list)
    utility_requirements: list[str] = Field(default_factory=list)
    building_code_risks: list[str] = Field(default_factory=list)
    required_professionals: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    implementation_complexity: Literal["Lower", "Moderate", "Higher", "Not Yet Determinable"] = "Not Yet Determinable"
    implementation_dependencies: list[str] = Field(default_factory=list)
    market_assumption_set_id: str | None = None
    cost_assumption_set_id: str | None = None
    gross_potential_income: Decimal | None = None
    effective_gross_income: Decimal | None = None
    operating_expenses: Decimal | None = None
    noi: Decimal | None = None
    hard_cost: Decimal | None = None
    soft_cost: Decimal | None = None
    contingency: Decimal | None = None
    total_development_cost: Decimal | None = None
    cost_per_unit: Decimal | None = None
    yield_on_cost: Decimal | None = None
    affordable_housing_result: AffordableHousingResult | None = None
    financial_risk_items: list[FinancialRiskItem] = Field(default_factory=list)
    financial_status: str | None = None
    financial_data_limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_ranges(self):
        for name in (
            "story_range", "footprint_range_sqft", "gross_floor_area_range_sqft",
            "net_residential_area_range_sqft", "unit_range", "parking_range",
            "average_unit_size_range_sqft",
        ):
            value = getattr(self, name)
            if value is not None and value[0] > value[1]:
                raise ValueError(f"{name} must be ordered low to high")
        return self


class DevelopmentOptionComparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lowest_approval_risk_option_id: str | None = None
    highest_intensity_option_id: str | None = None
    recommended_option_id: str | None = None
    comparison_notes: list[str] = Field(default_factory=list)


class DevelopmentOptionsResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    property_identifier: str | None = None
    normalized_address: str | None = None
    analysis_id: str | None = None
    context_version: str | None = None
    scenario_input_hash: str | None = None
    conservative: DevelopmentOption
    maximum_by_right: DevelopmentOption
    upside: DevelopmentOption
    selected_option_id: str | None = None
    comparison: DevelopmentOptionComparison
    shared_verified_inputs: list[str] = Field(default_factory=list)
    shared_unresolved_items: list[str] = Field(default_factory=list)
    source_refs: list[ScenarioEvidenceReference] = Field(default_factory=list)
    generated_without_llm: bool = True
    generated_without_retrieval: bool = True
    disclaimer: str = (
        "These are preliminary planning scenarios, not municipal development rights."
    )

    @model_validator(mode="after")
    def exactly_one_recommendation(self):
        if sum(
            option.recommended
            for option in (self.conservative, self.maximum_by_right, self.upside)
        ) != 1:
            raise ValueError("Exactly one development option must be recommended")
        return self
