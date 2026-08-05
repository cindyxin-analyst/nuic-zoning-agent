from __future__ import annotations

from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from src.schemas.financial import AffordableHousingResult, FinancialRiskItem
from src.schemas.geometry import (
    BuildableEnvelopeResult, ParcelGeometryAnalysis, PreliminaryMassingResult,
    TopographyResult,
)


class ScenarioInputStatus(str, Enum):
    VERIFIED = "verified"
    USER_ASSUMPTION = "user_assumption"
    NOT_FOUND_IN_APPLICABLE_SOURCES = "not_found_in_applicable_sources"
    USER_ASSUMPTION_NEEDED = "user_assumption_needed"
    REQUIRES_REVIEW = "requires_review"
    NOT_APPLICABLE = "not_applicable"
    NOT_SEPARATELY_REGULATED = "not_separately_regulated"
    CONFLICT = "conflict"


class ScenarioInputOrigin(str, Enum):
    PARCEL_FACT = "parcel_fact"
    REGULATORY_RULE = "regulatory_rule"
    USER_ASSUMPTION = "user_assumption"
    DERIVED = "derived"


class ScenarioCalculationStatus(str, Enum):
    CALCULATED = "calculated"
    VERIFIED_CALCULATION = "verified_calculation"
    ASSUMPTION_BASED_ESTIMATE = "assumption_based_estimate"
    NONCOMPLIANT_SCENARIO = "noncompliant_scenario"
    PARTIALLY_CALCULATED = "partially_calculated"
    BLOCKED = "blocked"
    REQUIRES_REVIEW = "requires_review"
    NOT_APPLICABLE = "not_applicable"


class FootprintCalculationMode(str, Enum):
    COVERAGE_CONTROLLED = "coverage_controlled"
    GEOMETRY_CONTROLLED = "geometry_controlled"
    USER_ASSUMED_FLOOR_PLATE = "user_assumed_floor_plate"
    UNRESOLVED = "unresolved"


class RiskAudience(str, Enum):
    DECISION_MAKER = "decision_maker"
    TECHNICAL_AUDIT = "technical_audit"


class DevelopmentRisk(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    category: str
    severity: Literal["high", "medium", "low"]
    title: str
    message: str
    resolution: str | None = None
    root_input: str | None = None
    affected_outputs: list[str] = Field(default_factory=list)
    audience: RiskAudience


class ScenarioEvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    section_id: str | None = None
    page_number: int | None = None
    source_index: str | None = None


class ScenarioNumericInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: Decimal | None = None
    units: str | None = None
    status: ScenarioInputStatus
    origin: ScenarioInputOrigin
    source_refs: list[ScenarioEvidenceReference] = Field(default_factory=list)
    note: str | None = None
    metadata: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_origin_and_value(self):
        if self.status is ScenarioInputStatus.VERIFIED and self.origin is ScenarioInputOrigin.REGULATORY_RULE and not self.source_refs:
            raise ValueError("Verified regulatory inputs require source_refs")
        if self.status in {
            ScenarioInputStatus.NOT_FOUND_IN_APPLICABLE_SOURCES,
            ScenarioInputStatus.USER_ASSUMPTION_NEEDED,
            ScenarioInputStatus.REQUIRES_REVIEW,
            ScenarioInputStatus.CONFLICT,
        } and self.value is not None:
            raise ValueError(f"{self.status.value} inputs cannot carry a calculation value")
        return self


class ScenarioTextInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str | None = None
    status: ScenarioInputStatus
    origin: ScenarioInputOrigin = ScenarioInputOrigin.REGULATORY_RULE
    source_refs: list[ScenarioEvidenceReference] = Field(default_factory=list)
    note: str | None = None
    metadata: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_source(self):
        if self.status is ScenarioInputStatus.VERIFIED and not self.source_refs:
            raise ValueError("Verified regulatory text requires source_refs")
        return self


def _missing_regulatory_numeric() -> ScenarioNumericInput:
    return ScenarioNumericInput(
        status=ScenarioInputStatus.NOT_FOUND_IN_APPLICABLE_SOURCES,
        origin=ScenarioInputOrigin.REGULATORY_RULE,
    )


def _missing_regulatory_text() -> ScenarioTextInput:
    return ScenarioTextInput(
        status=ScenarioInputStatus.NOT_FOUND_IN_APPLICABLE_SOURCES,
    )


class SetbackInputs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    front_ft: ScenarioNumericInput
    rear_ft: ScenarioNumericInput
    side_left_ft: ScenarioNumericInput
    side_right_ft: ScenarioNumericInput
    applicability_note: str | None = None


class StoryFloorPlateTier(BaseModel):
    model_config = ConfigDict(extra="forbid")
    min_story: int = Field(ge=1)
    max_story: int = Field(ge=1)
    floor_plate_sqft: ScenarioNumericInput

    @model_validator(mode="after")
    def validate_story_range(self):
        if self.max_story < self.min_story:
            raise ValueError("max_story must be greater than or equal to min_story")
        return self


class DensityLimitInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rate: Decimal | None = None
    basis: Literal["units_per_acre", "units_per_1000_sqft", "absolute_units", "lot_area_per_unit_sqft", "unknown"] = "unknown"
    status: ScenarioInputStatus
    source_refs: list[ScenarioEvidenceReference] = Field(default_factory=list)


class ParkingRatioInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rate: Decimal | None = None
    basis: Literal["spaces_per_unit", "spaces_per_1000_residential_sqft", "spaces_per_1000_nonresidential_sqft", "absolute_spaces", "unknown"] = "unknown"
    status: ScenarioInputStatus
    source_refs: list[ScenarioEvidenceReference] = Field(default_factory=list)


class OpenSpaceRequirementInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rate: Decimal | None = None
    basis: Literal["percent_of_lot", "percent_of_gross_floor_area", "sqft_per_unit", "absolute_sqft", "unknown"] = "unknown"
    status: ScenarioInputStatus
    source_refs: list[ScenarioEvidenceReference] = Field(default_factory=list)


class DevelopmentScenarioParcelInputs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lot_area_sqft: ScenarioNumericInput
    lot_width_ft: ScenarioNumericInput
    lot_depth_ft: ScenarioNumericInput
    parcel_geometry: dict | None = None
    current_building_gfa_sqft: ScenarioNumericInput = Field(
        default_factory=lambda: ScenarioNumericInput(
            status=ScenarioInputStatus.NOT_FOUND_IN_APPLICABLE_SOURCES,
            origin=ScenarioInputOrigin.PARCEL_FACT,
            note="Not available from current official sources",
        )
    )
    parcel_shape_status: Literal["rectangular", "irregular", "unknown"] = "unknown"
    frontage_count: int | None = None
    corner_lot_status: bool | None = None
    through_lot_status: bool | None = None


class DevelopmentScenarioRuleInputs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_lot_coverage_pct: ScenarioNumericInput
    max_stories: ScenarioNumericInput
    max_height_ft: ScenarioNumericInput
    far: ScenarioNumericInput
    minimum_lot_area_sqft: ScenarioNumericInput = Field(default_factory=_missing_regulatory_numeric)
    minimum_lot_width_ft: ScenarioNumericInput = Field(default_factory=_missing_regulatory_numeric)
    minimum_lot_depth_ft: ScenarioNumericInput = Field(default_factory=_missing_regulatory_numeric)
    building_type: ScenarioTextInput = Field(default_factory=_missing_regulatory_text)
    max_building_depth_ft: ScenarioNumericInput = Field(
        default_factory=_missing_regulatory_numeric
    )
    story_floor_plate_tiers: list[StoryFloorPlateTier] = Field(default_factory=list)
    stepback_rules_present: bool = False
    setbacks: SetbackInputs
    density_limit: DensityLimitInput
    parking_ratio: ParkingRatioInput
    open_space_requirement: OpenSpaceRequirementInput


class DevelopmentScenarioAssumptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    planning_efficiency_pct: ScenarioNumericInput
    average_unit_size_sqft: ScenarioNumericInput
    ground_floor_nonresidential_sqft: ScenarioNumericInput
    scenario_stories: ScenarioNumericInput | None = None
    parking_area_sqft: ScenarioNumericInput | None = None
    other_nonresidential_sqft: ScenarioNumericInput | None = None
    parking_spaces_per_unit: ScenarioNumericInput | None = None
    average_floor_to_floor_height_ft: ScenarioNumericInput | None = None
    assumed_average_floor_plate_sqft: ScenarioNumericInput | None = None
    assumed_floor_plate_pct_of_lot: ScenarioNumericInput | None = None
    apply_rectangular_setback_estimate: bool = False

    @model_validator(mode="after")
    def validate_floor_plate_choice(self):
        if (
            self.assumed_average_floor_plate_sqft is not None
            and self.assumed_floor_plate_pct_of_lot is not None
        ):
            raise ValueError("Choose only one planning floor-plate assumption")
        return self


class DevelopmentScenarioInputs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parcel: DevelopmentScenarioParcelInputs
    rules: DevelopmentScenarioRuleInputs
    assumptions: DevelopmentScenarioAssumptions
    field_diagnostics: list[dict[str, object]] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    source_lineage: dict[str, list[ScenarioEvidenceReference]] = Field(default_factory=dict)


class EligibilityCheckResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    status: Literal["pass", "fail", "requires_review", "not_applicable", "blocked"]
    actual_value: Decimal | int | str | None = None
    required_value: Decimal | int | str | None = None
    units: str | None = None
    actual_label: str | None = None
    requirement_label: str | None = None
    reason: str | None = None
    actual_source_refs: list[ScenarioEvidenceReference] = Field(default_factory=list)
    requirement_source_refs: list[ScenarioEvidenceReference] = Field(default_factory=list)


class LotEligibilityResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lot_area_status: Literal["pass", "fail", "requires_review", "not_applicable"]
    lot_width_status: Literal["pass", "fail", "requires_review", "not_applicable"]
    lot_depth_status: Literal["pass", "fail", "requires_review", "not_applicable"]
    overall_status: Literal["pass", "fail", "requires_review", "not_applicable"]
    checks: dict[str, EligibilityCheckResult] = Field(default_factory=dict)


class ScenarioCalculationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    value: Decimal | int | None = None
    raw_value: Decimal | None = None
    units: str | None = None
    status: ScenarioCalculationStatus
    formula: str | None = None
    input_names: list[str] = Field(default_factory=list)
    input_origins: dict[str, ScenarioInputOrigin] = Field(default_factory=dict)
    controlling_constraint: str | None = None
    rounding_method: str | None = None
    missing_inputs: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_refs: list[ScenarioEvidenceReference] = Field(default_factory=list)
    basis: str | None = None
    verification_needed: bool = False


class DevelopmentScenarioResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: ScenarioCalculationStatus
    calculations: dict[str, ScenarioCalculationResult]
    footprint_calculation_mode: FootprintCalculationMode = (
        FootprintCalculationMode.UNRESOLVED
    )
    constraints: dict[str, str]
    lot_eligibility: LotEligibilityResult | None = None
    missing_inputs: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    disclaimer: str = "This is a planning estimate, not an approved unit count."
    limitations: str = "The calculation is based on the verified rules, parcel facts, and planning assumptions shown above. Missing or unresolved requirements may reduce the actual development capacity."
    site_specific_limitations: str = (
        "Final development capacity may be affected by site plan review, design "
        "requirements, fire and building codes, accessibility, circulation, "
        "utilities, environmental conditions, agency approvals, and other "
        "property-specific constraints."
    )
    environmental_risks: list[DevelopmentRisk] = Field(default_factory=list)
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
    parcel_geometry_analysis: ParcelGeometryAnalysis | None = None
    topography_result: TopographyResult | None = None
    buildable_envelope: BuildableEnvelopeResult | None = None
    preliminary_massing: PreliminaryMassingResult | None = None
    geometry_status: str | None = None
    geometry_limitations: list[str] = Field(default_factory=list)
    ground_footprint_sqft: Decimal | None = None
    gross_envelope_sqft: Decimal | None = None
    gfa_by_story: dict[str, Decimal] = Field(default_factory=dict)


class PreliminaryEnvelopeSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_id: str | None = None
    footprint_value_sqft: Decimal | None = None
    footprint_status: str
    footprint_basis: str | None = None
    gross_floor_area_sqft: Decimal | None = None
    gross_floor_area_status: str
    gross_floor_area_basis: str | None = None
    estimated_units: int | None = None
    estimated_units_status: str
    estimated_units_basis: str | None = None
    scenario_height_ft: Decimal | None = None
    height_status: str | None = None
    controlling_constraints: list[str] = Field(default_factory=list)
    assumptions_used: list[str] = Field(default_factory=list)
    source_refs: list[ScenarioEvidenceReference] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
