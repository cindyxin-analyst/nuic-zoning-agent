from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.schemas.property_rules import SourceCitation

RequirementStatus = Literal[
    "Verified Required", "Likely Required", "May Be Required", "Not Verified",
    "Verified Not Required", "Source Unavailable", "Requires Agency Confirmation",
    "Not Applicable",
]
StepStatus = Literal[
    "Required", "Likely Required", "May Be Required", "Optional",
    "Not Applicable", "Requires Confirmation", "Blocked by Missing Information",
]
ScreeningStatus = Literal[
    "Preliminary Screening Complete", "Partially Screened", "Not Calculable",
    "Requires Architect Review", "Source Unavailable",
]


class FeeReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fee_name: str
    amount: float | None = None
    amount_type: Literal["Fixed", "Formula-based", "Deposit", "Escrow", "Variable", "Not Verified"]
    calculation_basis: str | None = None
    effective_date: date | None = None
    source_citation: SourceCitation | None = None
    verification_status: str = "Not Verified"


class AgencyReviewRequirement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requirement_id: str
    agency: str
    agency_level: str
    review_type: str
    trigger_type: str
    trigger_description: str
    trigger_status: str
    requirement_status: RequirementStatus
    applicability_status: str
    required_documents: list[str] = Field(default_factory=list)
    required_professionals: list[str] = Field(default_factory=list)
    required_prior_approvals: list[str] = Field(default_factory=list)
    known_submission_steps: list[str] = Field(default_factory=list)
    known_fees: list[FeeReference] = Field(default_factory=list)
    estimated_timing_notes: list[str] = Field(default_factory=list)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    data_quality_notes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    valid_as_of: date | None = None

    @model_validator(mode="after")
    def verified_requires_source(self):
        if self.requirement_status in {"Verified Required", "Verified Not Required"} and not self.source_citations:
            raise ValueError("Verified requirement statuses require a source citation")
        return self


class UtilityReviewResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    water_service_review_status: str = "Not Verified"
    water_connection_type: str | None = None
    water_service_upgrade_likely: bool | None = None
    sewer_service_review_status: str = "Not Verified"
    new_sewer_connection_likely: bool | None = None
    sewer_connection_modification_likely: bool | None = None
    sewer_capacity_verified: bool | None = None
    stormwater_review_status: str = "Not Verified"
    stormwater_management_review_likely: bool | None = None
    treatment_works_approval_status: str = "Not Verified"
    treatment_works_approval_likely: bool | None = None
    fire_service_review_status: str = "Not Verified"
    fire_flow_confirmation_required: bool | None = None
    electric_service_review_status: str = "Not Verified"
    electric_service_upgrade_likely: bool | None = None
    gas_service_review_status: str = "Not Verified"
    gas_availability_verified: bool | None = None
    utility_requirements: list[AgencyReviewRequirement] = Field(default_factory=list)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    data_quality_notes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    overall_status: str = "Not Verified"


class BuildingCodeAssumptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_type: str | None = None
    new_construction: bool | None = None
    addition: bool | None = None
    rehabilitation: bool | None = None
    change_of_use: bool | None = None
    principal_use: str | None = None
    secondary_uses: list[str] = Field(default_factory=list)
    mixed_use: bool | None = None
    construction_type: str | None = None
    sprinklered: bool | None = None
    elevator_proposed: bool | None = None
    basement_present: bool | None = None
    cellar_present: bool | None = None
    occupant_load_inputs: dict[str, float] = Field(default_factory=dict)
    floor_use_assignments: dict[str, str] = Field(default_factory=dict)
    accessible_route_assumption: bool | None = None


class BuildingCodeScreeningResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    screening_status: ScreeningStatus
    probable_use_groups: list[str] = Field(default_factory=list)
    probable_mixed_use: bool | None = None
    assumed_construction_type: str | None = None
    construction_type_status: str = "Not Verified"
    height_area_review_required: bool | None = None
    sprinkler_likely_required: bool | None = None
    fire_alarm_review_required: bool | None = None
    elevator_review_required: bool | None = None
    accessibility_review_required: bool | None = None
    egress_complexity: str | None = None
    fire_separation_review_required: bool | None = None
    occupancy_separation_review_required: bool | None = None
    change_of_use_trigger: bool | None = None
    rehabilitation_subcode_may_apply: bool | None = None
    energy_code_review_required: bool | None = None
    plumbing_review_required: bool | None = None
    electrical_review_required: bool | None = None
    mechanical_review_required: bool | None = None
    required_professionals: list[str] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    overall_conclusion: str

    @model_validator(mode="after")
    def prohibit_compliance_claims(self):
        forbidden = ("code compliant", "permit ready", "approved")
        if any(word in self.overall_conclusion.casefold() for word in forbidden):
            raise ValueError("Preliminary screening cannot assert compliance or approval")
        return self


class ApprovalPathStep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step_id: str
    sequence: int = Field(ge=1)
    phase: str
    title: str
    description: str
    responsible_party: str | None = None
    responsible_agency: str | None = None
    trigger: str
    status: StepStatus
    prerequisites: list[str] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    required_professionals: list[str] = Field(default_factory=list)
    can_run_in_parallel_with: list[str] = Field(default_factory=list)
    blocking_dependencies: list[str] = Field(default_factory=list)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ApprovalPathResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_path_type: str
    board_route: str | None = None
    steps: list[ApprovalPathStep] = Field(default_factory=list)
    audit_steps: list[ApprovalPathStep] = Field(default_factory=list, exclude=True)
    critical_path_step_ids: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    required_professionals: list[str] = Field(default_factory=list)
    required_agencies: list[str] = Field(default_factory=list)
    pre_application_recommendations: list[str] = Field(default_factory=list)
    risk_notes: list[str] = Field(default_factory=list)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    overall_status: str
