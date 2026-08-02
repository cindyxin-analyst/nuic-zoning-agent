from __future__ import annotations

from enum import Enum
import os
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.buildable_calculations import CalculationResult, DeliverabilityGate
from src.evidence_validation import RuleFinding, SourceCitation


CONCEPT_FEATURE_FLAG = "NUIC_ENABLE_BUILDABLE_CONCEPT_V1"


class DevelopmentProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_type: str
    new_construction_or_renovation: str
    intended_uses: list[str] = Field(default_factory=list)
    desired_units: int | None = None
    unit_mix: dict[str, Any] | None = None
    desired_stories: int | None = None
    desired_height_ft: float | None = None
    commercial_area_sqft: float | None = None
    office_area_sqft: float | None = None
    parking_spaces: int | None = None
    loading_spaces: int | None = None
    demolition_scope: str | None = None
    existing_building_reuse: bool | None = None
    budget_range: str | None = None
    priorities: list[str] = Field(default_factory=list)


class SiteFactBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parcel_geometry: Any = None
    lot_area_sqft: float | None = None
    lot_width_ft: float | None = None
    lot_depth_ft: float | None = None
    frontage: list[Any] = Field(default_factory=list)
    corner_lot: bool | None = None
    through_lot: bool | None = None
    existing_footprint: float | None = None
    existing_height: float | None = None
    existing_legal_use: str | None = None
    easements: list[Any] = Field(default_factory=list)
    curb_cuts: list[Any] = Field(default_factory=list)
    flood_result: Any = None
    environmental_result: Any = None
    historic_result: Any = None
    overlay_result: Any = None
    phase16_verification_status: str = "unresolved"


class DevelopmentOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    option_type: str
    proposed_uses: list[str] = Field(default_factory=list)
    stories: int | None = None
    height_ft: float | None = None
    footprint_sqft: float | None = None
    gross_envelope_sqft: float | None = None
    estimated_units: int | None = None
    parking_strategy: str | None = None
    open_space_strategy: str | None = None
    access_loading_strategy: str | None = None
    applied_bonuses: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    required_approvals: list[str] = Field(default_factory=list)
    blocking_unknowns: list[str] = Field(default_factory=list)
    calculations: list[CalculationResult] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)
    status: str
    value_provenance: dict[str, Any] = Field(default_factory=dict)
    preliminary_only: bool = True
    architect_review_required: bool = True


class HumanReviewType(str, Enum):
    DOCUMENT_CURRENTNESS = "document_adoption_currentness_review"
    AMENDMENT_RECONCILIATION = "amendment_reconciliation"
    ZONE_CROSSWALK = "zone_crosswalk_approval"
    LOW_OCR = "low_confidence_ocr_review"
    MAP_INTERPRETATION = "map_interpretation_review"
    GOLD_ANNOTATION = "gold_case_annotation"
    SURVEY = "survey_verification"
    ARCHITECT_PLANNER = "architect_planner_review"
    STRUCTURAL_MEP = "structural_mep_review"
    MUNICIPAL = "municipal_zdl_zra_permit_review"


class ReviewTask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_type: HumanReviewType
    reason: str
    status: str = "pending"
    verification_level: str = "AI verified from official source"


class BuildableConceptResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = "buildable-concept-v1"
    options: list[DevelopmentOption]
    deliverability_gate: DeliverabilityGate
    review_tasks: list[ReviewTask] = Field(default_factory=list)
    disclaimer: str = (
        "Preliminary planning concept only; not approved, definitely buildable, "
        "or a guaranteed permit."
    )


def build_preliminary_concept(
    *,
    proposal: DevelopmentProposal,
    site_facts: SiteFactBundle,
    verified_findings: list[RuleFinding],
    calculations: list[CalculationResult],
    deliverability_gate: DeliverabilityGate,
    feature_enabled: bool | None = None,
) -> BuildableConceptResult:
    enabled = (
        os.getenv(CONCEPT_FEATURE_FLAG) == "1"
        if feature_enabled is None else feature_enabled
    )
    if not enabled:
        raise RuntimeError(f"Buildable concept generation is disabled by {CONCEPT_FEATURE_FLAG}.")
    citations = _deduplicate_citations(
        citation for finding in verified_findings
        if finding.status.value in {"verified", "conditional"}
        for citation in finding.citations
    )
    verified = [item for item in verified_findings if item.status.value == "verified"]
    conditional = [item for item in verified_findings if item.status.value == "conditional"]
    values = {item.topic.value: item.normalized_value for item in verified}
    calc = {item.calculation_type: item for item in calculations}
    footprint = _output(calc.get("buildable_footprint"))
    gross = _output(calc.get("gross_envelope"))
    units = _output(calc.get("unit_capacity"))
    unknowns = _blocking_unknowns(deliverability_gate)
    uses = proposal.intended_uses or list(values.get("permitted_uses") or [])
    conservative_stories = values.get("min_stories") or (
        max(1, int(values["max_stories"]) - 1) if values.get("max_stories") else None
    )
    maximum_stories = values.get("max_stories")
    shared = [item for item in calculations if item.reproducible]
    conservative = DevelopmentOption(
        name="Option A: Conservative By-Right",
        option_type="conservative_by_right",
        proposed_uses=uses,
        stories=conservative_stories,
        height_ft=None,
        footprint_sqft=footprint,
        gross_envelope_sqft=(
            footprint * conservative_stories
            if footprint is not None and conservative_stories is not None else None
        ),
        estimated_units=units,
        parking_strategy="Use only verified minimum/maximum parking calculations.",
        conditions=[condition for item in verified for condition in item.conditions],
        blocking_unknowns=unknowns,
        calculations=shared,
        citations=citations,
        status="potentially_by_right" if not unknowns else "not_enough_information",
    )
    maximum = DevelopmentOption(
        name="Option B: Maximum Verified Envelope",
        option_type="maximum_verified_envelope",
        proposed_uses=uses,
        stories=maximum_stories,
        height_ft=values.get("max_height"),
        footprint_sqft=footprint,
        gross_envelope_sqft=gross,
        estimated_units=units,
        parking_strategy="Apply verified parking range; do not infer exemptions.",
        conditions=[condition for item in verified for condition in item.conditions],
        blocking_unknowns=unknowns,
        calculations=shared,
        citations=citations,
        status="potentially_by_right" if not unknowns else "not_enough_information",
    )
    conditional_option = DevelopmentOption(
        name="Option C: Conditional / Approval-Dependent",
        option_type="conditional_approval_dependent",
        proposed_uses=uses,
        stories=proposal.desired_stories,
        height_ft=proposal.desired_height_ft,
        footprint_sqft=footprint,
        gross_envelope_sqft=gross,
        estimated_units=proposal.desired_units or units,
        parking_strategy="Conditional; verify eligibility and municipal approvals.",
        applied_bonuses=[item.topic.value for item in conditional],
        conditions=[condition for item in conditional for condition in item.conditions],
        required_approvals=["Architect/planner review", "Municipal zoning/permit review"],
        blocking_unknowns=unknowns + [
            dependency for item in conditional for dependency in item.dependencies
        ],
        calculations=shared,
        citations=citations,
        status="conditionally_feasible" if conditional else "not_enough_information",
    )
    reviews = [
        ReviewTask(
            review_type=HumanReviewType.ARCHITECT_PLANNER,
            reason="Concept geometry, program and code coordination require professional review.",
        ),
        ReviewTask(
            review_type=HumanReviewType.MUNICIPAL,
            reason="Only the municipality can issue formal zoning and permit approvals.",
            verification_level="Municipality-reviewed",
        ),
    ]
    if site_facts.phase16_verification_status != "verified":
        reviews.append(ReviewTask(
            review_type=HumanReviewType.SURVEY,
            reason="Parcel geometry/frontage is not verified by the Phase 16 pipeline.",
            verification_level="Human-reviewed",
        ))
    return BuildableConceptResult(
        options=[conservative, maximum, conditional_option],
        deliverability_gate=deliverability_gate,
        review_tasks=reviews,
    )


def _output(result: CalculationResult | None) -> Any:
    return result.output if result is not None and result.reproducible else None


def _blocking_unknowns(gate: DeliverabilityGate) -> list[str]:
    return [
        field for field in (
            "controlling_zoning_verified", "current_document_verified",
            "parcel_geometry_verified", "use_resolved", "height_resolved",
            "setbacks_resolved", "parking_resolved", "historic_overlay_resolved",
            "flood_environment_checked", "calculations_reproducible",
        ) if not getattr(gate, field)
    ] + list(gate.blocking_conflicts)


def _deduplicate_citations(items):
    output, seen = [], set()
    for item in items:
        key = (item.document_id, item.pdf_page_number, item.section_identifier,
               item.table_title, item.excerpt)
        if key not in seen:
            seen.add(key)
            output.append(item)
    return output
