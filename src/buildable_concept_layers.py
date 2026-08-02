from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.buildable_calculations import CalculationResult


class ValueProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: Any
    unit: str | None = None
    basis: list[str] = Field(default_factory=list)
    excluded_rules: list[str] = Field(default_factory=list)
    citation_ids: list[str] = Field(default_factory=list)
    finding_ids: list[str] = Field(default_factory=list)
    verified: bool


class RegulatoryEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    layer: str = "regulatory_envelope"
    uses: ValueProvenance | None = None
    max_stories: ValueProvenance | None = None
    max_height_ft: ValueProvenance | None = None
    setbacks: dict[str, ValueProvenance] = Field(default_factory=dict)
    coverage: ValueProvenance | None = None
    parking: ValueProvenance | None = None
    unresolved_rules: list[str] = Field(default_factory=list)


class GeometryEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    layer: str = "geometry_envelope"
    phase16_status: str
    setback_polygon: Any = None
    footprint_sqft: float | None = None
    floor_plates_sqft: list[float] = Field(default_factory=list)
    calculations: list[CalculationResult] = Field(default_factory=list)
    unresolved_geometry: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def fail_closed_without_phase16(self) -> "GeometryEnvelope":
        if self.phase16_status != "verified" and (
            self.setback_polygon is not None
            or self.footprint_sqft is not None
            or self.floor_plates_sqft
        ):
            raise ValueError("Geometry values require verified Phase 16 output.")
        return self


class PracticalConcept(BaseModel):
    model_config = ConfigDict(extra="forbid")
    layer: str = "practical_concept"
    circulation_allowance_pct: float | None = None
    stairs: int | None = None
    elevators: int | None = None
    mechanical_space_sqft: float | None = None
    light_air_strategy: str | None = None
    parking_layout_feasibility: str = "requires_architect_review"
    loading_strategy: str | None = None
    gross_to_net_efficiency: float | None = None
    estimated_unit_mix: dict[str, int] | None = None
    structural_core_assumptions: list[str] = Field(default_factory=list)
    preliminary_only: bool = True
    architect_review_required: bool = True


class ConceptLayers(BaseModel):
    model_config = ConfigDict(extra="forbid")
    regulatory: RegulatoryEnvelope
    geometry: GeometryEnvelope
    practical: PracticalConcept | None = None


class EnhancedDeliverabilityStatus(str, Enum):
    VERIFIED_PRELIMINARY = "verified_preliminary"
    PARTIALLY_VERIFIED = "partially_verified"
    NOT_ENOUGH_INFORMATION = "not_enough_information"
    CONFLICTING_SOURCES = "conflicting_sources"
    HUMAN_REVIEW_REQUIRED = "human_review_required"
    MUNICIPAL_CONFIRMATION_REQUIRED = "municipal_confirmation_required"


class EnhancedDeliverabilityGate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conclusion_level: str = "preliminary"
    legal_reliance_allowed: bool = False
    municipal_confirmation_required: bool = True
    parcel_geometry_verified: bool
    critical_rules_verified: bool
    setbacks_resolved: bool
    source_currency_verified: bool
    calculations_reproducible: bool
    blocking_conflicts: list[str] = Field(default_factory=list)
    blocking_missing_items: list[str] = Field(default_factory=list)
    required_human_reviews: list[str] = Field(default_factory=list)
    status: EnhancedDeliverabilityStatus
    permitted_language: str


def build_enhanced_deliverability_gate(
    *,
    parcel_geometry_verified: bool,
    critical_rules_verified: bool,
    setbacks_resolved: bool,
    source_currency_verified: bool,
    calculations_reproducible: bool,
    blocking_conflicts: list[str] | None = None,
    blocking_missing_items: list[str] | None = None,
    required_human_reviews: list[str] | None = None,
) -> EnhancedDeliverabilityGate:
    conflicts = blocking_conflicts or []
    missing = blocking_missing_items or []
    reviews = required_human_reviews or []
    complete = all((
        parcel_geometry_verified, critical_rules_verified, setbacks_resolved,
        source_currency_verified, calculations_reproducible,
    ))
    if conflicts:
        status = EnhancedDeliverabilityStatus.CONFLICTING_SOURCES
        language = "The controlling sources conflict and require planner or municipal review."
    elif missing:
        status = EnhancedDeliverabilityStatus.NOT_ENOUGH_INFORMATION
        language = "A reliable buildable concept cannot yet be calculated because required information is missing."
    elif reviews:
        status = EnhancedDeliverabilityStatus.HUMAN_REVIEW_REQUIRED
        language = "The preliminary result requires the listed professional reviews."
    elif complete:
        status = EnhancedDeliverabilityStatus.VERIFIED_PRELIMINARY
        language = "Based on the currently verified official sources, this is a preliminary planning result."
    else:
        status = EnhancedDeliverabilityStatus.PARTIALLY_VERIFIED
        language = "Only part of the preliminary result is currently verified."
    return EnhancedDeliverabilityGate(
        parcel_geometry_verified=parcel_geometry_verified,
        critical_rules_verified=critical_rules_verified,
        setbacks_resolved=setbacks_resolved,
        source_currency_verified=source_currency_verified,
        calculations_reproducible=calculations_reproducible,
        blocking_conflicts=conflicts,
        blocking_missing_items=missing,
        required_human_reviews=reviews,
        status=status,
        permitted_language=language,
    )


UNREPRODUCIBLE_INPUT_STATUSES = frozenset({
    "missing", "unresolved", "conflicting", "low_confidence", "stale",
    "human_review_only",
})


def enforce_calculation_provenance(result: CalculationResult) -> CalculationResult:
    blocked = [
        name for name, status in result.critical_input_statuses.items()
        if status in UNREPRODUCIBLE_INPUT_STATUSES
    ]
    if not blocked:
        return result
    return result.model_copy(update={
        "output": None,
        "reproducible": False,
        "limitations": [
            *result.limitations,
            f"Critical inputs are not verified: {', '.join(blocked)}.",
        ],
    })


def validate_option_provenance(
    option_type: str, values: dict[str, ValueProvenance],
) -> list[str]:
    errors: list[str] = []
    for name, provenance in values.items():
        if option_type in {"conservative_by_right", "maximum_verified_envelope"}:
            if not provenance.verified:
                errors.append(f"{name}:unverified")
            if any("bonus" in item or "variance" in item for item in provenance.basis):
                errors.append(f"{name}:conditional_rule_forbidden")
    return errors
