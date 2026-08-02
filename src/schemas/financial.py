from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.schemas.property_rules import SourceCitation

MarketSourceType = Literal[
    "Official Public Dataset", "Licensed Market Dataset", "Internal Planning Assumption",
    "User-Provided Assumption", "Broker-Provided Assumption", "Appraisal Input", "Not Verified",
]
CostSourceType = Literal[
    "Licensed Cost Database", "Contractor Estimate", "Internal Planning Assumption",
    "User-Provided Assumption", "Professional Estimate", "Not Verified",
]
FinancialStatus = Literal[
    "Calculated", "Partially Calculated", "Not Calculable", "Requires Review",
    "Missing Market Inputs", "Missing Cost Inputs", "Conflicting Inputs",
]


class MarketAssumptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assumption_set_id: str
    version: str = "1"
    market_geography: str | None = None
    market_as_of_date: date | None = None
    residential_rent_by_unit_type: dict[str, Decimal] = Field(default_factory=dict)
    average_residential_rent_monthly: Decimal | None = None
    commercial_rent_per_sqft_annual: Decimal | None = None
    parking_income_per_space_monthly: Decimal | None = None
    other_income_per_unit_monthly: Decimal | None = None
    residential_vacancy_rate: Decimal | None = None
    commercial_vacancy_rate: Decimal | None = None
    operating_expense_ratio: Decimal | None = None
    operating_expense_per_unit_annual: Decimal | None = None
    management_fee_rate: Decimal | None = None
    replacement_reserve_per_unit_annual: Decimal | None = None
    rent_growth_rate: Decimal | None = None
    expense_growth_rate: Decimal | None = None
    source_type: MarketSourceType = "Not Verified"
    source_name: str | None = None
    source_date: date | None = None
    source_geography: str | None = None
    source_citations: list[SourceCitation] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    content_hash: str | None = None
    superseded: bool = False

    @field_validator("residential_rent_by_unit_type")
    @classmethod
    def valid_rents(cls, value):
        allowed = {"studio", "one_bedroom", "two_bedroom", "three_bedroom", "other"}
        if set(value) - allowed or any(item < 0 for item in value.values()):
            raise ValueError("Unit types must be canonical and rents non-negative")
        return value

    @field_validator(
        "commercial_rent_per_sqft_annual", "parking_income_per_space_monthly",
        "other_income_per_unit_monthly", "operating_expense_per_unit_annual",
        "replacement_reserve_per_unit_annual", "average_residential_rent_monthly",
    )
    @classmethod
    def nonnegative_money(cls, value):
        if value is not None and value < 0: raise ValueError("Amounts cannot be negative")
        return value

    @field_validator(
        "residential_vacancy_rate", "commercial_vacancy_rate", "operating_expense_ratio",
        "management_fee_rate", "rent_growth_rate", "expense_growth_rate",
    )
    @classmethod
    def valid_rate(cls, value):
        if value is not None and not Decimal("0") <= value <= Decimal("1"):
            raise ValueError("Rates must be between 0 and 1")
        return value


class CostAssumptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assumption_set_id: str
    version: str = "1"
    cost_as_of_date: date | None = None
    cost_geography: str | None = None
    building_type: str | None = None
    construction_type: str | None = None
    source_owner: str | None = None
    hard_cost_per_gross_sqft: Decimal | None = None
    residential_hard_cost_per_sqft: Decimal | None = None
    commercial_hard_cost_per_sqft: Decimal | None = None
    parking_hard_cost_per_space: Decimal | None = None
    demolition_cost: Decimal | None = None
    site_work_cost: Decimal | None = None
    environmental_remediation_allowance: Decimal | None = None
    utility_connection_allowance: Decimal | None = None
    offsite_improvement_allowance: Decimal | None = None
    professional_fee_allowance: Decimal | None = None
    soft_cost_rate: Decimal | None = None
    contingency_rate: Decimal | None = None
    financing_cost_rate: Decimal | None = None
    developer_fee_rate: Decimal | None = None
    acquisition_cost: Decimal | None = None
    closing_cost: Decimal | None = None
    permit_and_agency_fee_allowance: Decimal | None = None
    source_type: CostSourceType = "Not Verified"
    source_name: str | None = None
    source_date: date | None = None
    source_geography: str | None = None
    source_citations: list[SourceCitation] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    content_hash: str | None = None
    superseded: bool = False

    @field_validator(
        "hard_cost_per_gross_sqft", "residential_hard_cost_per_sqft",
        "commercial_hard_cost_per_sqft", "parking_hard_cost_per_space",
        "demolition_cost", "site_work_cost", "environmental_remediation_allowance",
        "utility_connection_allowance", "offsite_improvement_allowance",
        "professional_fee_allowance", "acquisition_cost", "closing_cost",
        "permit_and_agency_fee_allowance",
    )
    @classmethod
    def nonnegative(cls, value):
        if value is not None and value < 0: raise ValueError("Costs cannot be negative")
        return value

    @field_validator("soft_cost_rate", "contingency_rate", "financing_cost_rate", "developer_fee_rate")
    @classmethod
    def valid_rate(cls, value):
        if value is not None and not Decimal("0") <= value <= Decimal("1"):
            raise ValueError("Rates must be between 0 and 1")
        return value

    @model_validator(mode="after")
    def cost_basis_not_double_counted(self):
        if self.hard_cost_per_gross_sqft is not None and (
            self.residential_hard_cost_per_sqft is not None or
            self.commercial_hard_cost_per_sqft is not None
        ):
            raise ValueError("CONFLICTING_COST_BASIS")
        if self.source_type in {"Contractor Estimate", "Professional Estimate"} and not self.source_citations:
            raise ValueError("Project-specific estimates require source citations")
        return self


class FinancialCalculationStep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    calculation_id: str
    label: str
    formula: str
    inputs: dict[str, Decimal | int | str | None] = Field(default_factory=dict)
    intermediate_result: Decimal | None = None
    final_result: Decimal | None = None
    unit: str
    input_sources: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class FinancialRiskItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    risk_type: str
    description: str
    cost_status: Literal["Priced", "Unpriced", "Not Applicable", "Requires Review"]
    cost_allowance: Decimal | None = None
    source_trigger: str
    scenario_impact: str
    required_confirmation: str

    @model_validator(mode="after")
    def priced_requires_allowance(self):
        if self.cost_status == "Priced" and self.cost_allowance is None:
            raise ValueError("Priced risk requires an allowance")
        if self.cost_status != "Priced" and self.cost_allowance is not None:
            raise ValueError("Unpriced risk cannot fabricate an allowance")
        return self


class AffordableHousingResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    applicability_status: str
    applicable_program: str | None = None
    total_units: int | None = None
    set_aside_rate: Decimal | None = None
    raw_set_aside_units: Decimal | None = None
    required_onsite_affordable_units: int | None = None
    fractional_unit: Decimal | None = None
    contribution_rate_per_fractional_unit: Decimal | None = None
    estimated_contribution: Decimal | None = None
    rounding_rule: str | None = None
    income_tier: str | None = None
    bedroom_distribution: dict[str, int] = Field(default_factory=dict)
    restricted_rent_inputs: dict[str, Decimal] = Field(default_factory=dict)
    market_rate_gross_rent: Decimal | None = None
    restricted_gross_rent: Decimal | None = None
    estimated_affordability_revenue_delta: Decimal | None = None
    source_citations: list[SourceCitation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)


class FinancialFeasibilityResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str
    calculation_status: FinancialStatus
    currency: Literal["USD"] = "USD"
    calculation_version: str = "phase27-v1"
    scenario_fingerprint: str | None = None
    zoning_result_fingerprint: str | None = None
    residential_units_total: int | None = None
    residential_unit_mix: dict[str, int] = Field(default_factory=dict)
    residential_gross_area_sqft: Decimal | None = None
    residential_net_area_sqft: Decimal | None = None
    commercial_area_sqft: Decimal | None = None
    parking_spaces: int | None = None
    gross_residential_rent_annual: Decimal | None = None
    gross_commercial_rent_annual: Decimal | None = None
    parking_income_annual: Decimal | None = None
    other_income_annual: Decimal | None = None
    gross_potential_income: Decimal | None = None
    vacancy_loss: Decimal | None = None
    effective_gross_income: Decimal | None = None
    operating_expenses: Decimal | None = None
    management_fee: Decimal | None = None
    replacement_reserve: Decimal | None = None
    net_operating_income: Decimal | None = None
    hard_cost: Decimal | None = None
    soft_cost: Decimal | None = None
    contingency: Decimal | None = None
    financing_cost: Decimal | None = None
    developer_fee: Decimal | None = None
    acquisition_cost: Decimal | None = None
    total_development_cost: Decimal | None = None
    cost_per_unit: Decimal | None = None
    cost_per_gross_sqft: Decimal | None = None
    noi_per_unit: Decimal | None = None
    yield_on_cost: Decimal | None = None
    required_noi_for_target_yield: Decimal | None = None
    required_average_rent_for_target_yield: Decimal | None = None
    market_assumption_set_id: str | None = None
    market_assumption_version: str | None = None
    cost_assumption_set_id: str | None = None
    cost_assumption_version: str | None = None
    affordable_housing_result: AffordableHousingResult | None = None
    financial_risk_items: list[FinancialRiskItem] = Field(default_factory=list)
    calculation_steps: list[FinancialCalculationStep] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    data_quality_notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def area_consistency(self):
        if self.residential_net_area_sqft is not None and self.residential_gross_area_sqft is not None and self.residential_net_area_sqft > self.residential_gross_area_sqft:
            if not any("net area" in warning.casefold() for warning in self.warnings):
                raise ValueError("Net area cannot exceed gross area without explanation")
        return self
