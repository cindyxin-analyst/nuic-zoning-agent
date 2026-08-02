from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.validation import ValidatedRegulatoryAssertion, ValidatedReportPayload, ValidationResult


class ConfidenceLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ConfidenceProfile(str, Enum):
    DEVELOPMENT_ENVELOPE = "development_envelope"
    FULL_ZONING_FEASIBILITY = "full_zoning_feasibility"


CONFIDENCE_DISPLAY_LABELS = {
    ConfidenceLevel.HIGH: "High",
    ConfidenceLevel.MEDIUM: "Medium",
    ConfidenceLevel.LOW: "Low",
}


class ConfidenceComponentCode(str, Enum):
    PARCEL_MATCH = "parcel_match"
    ZONING_MATCH = "zoning_match"
    PRIMARY_OFFICIAL_DOCUMENT = "primary_official_document"
    HEIGHT_RULE_SUPPORTED = "height_rule_supported"
    COVERAGE_RULE_SUPPORTED = "coverage_rule_supported"
    USE_RULE_SUPPORTED = "use_rule_supported"
    PARKING_RULE_SUPPORTED = "parking_rule_supported"
    NO_UNRESOLVED_SOURCE_CONFLICTS = "no_unresolved_source_conflicts"


class ConfidenceComponentStatus(str, Enum):
    SATISFIED = "satisfied"
    NOT_SATISFIED = "not_satisfied"
    NOT_APPLICABLE = "not_applicable"


class ConfidenceComponentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ConfidenceComponentCode
    label: str
    weight: int = Field(ge=0)
    points_awarded: int = Field(ge=0)
    status: ConfidenceComponentStatus
    explanation: str
    supporting_fields: list[str] = Field(default_factory=list)
    validation_codes: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def points_do_not_exceed_weight(self) -> "ConfidenceComponentResult":
        if self.points_awarded > self.weight:
            raise ValueError("points_awarded cannot exceed component weight")
        return self


class ConfidenceResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_score: int = Field(ge=0, le=100)
    internal_score: int = Field(ge=0, le=100)
    level: ConfidenceLevel
    profile: ConfidenceProfile = ConfidenceProfile.DEVELOPMENT_ENVELOPE
    display_label: str
    components: list[ConfidenceComponentResult]
    strengths: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    applied_caps: list[str] = Field(default_factory=list)
    report_generation_allowed: bool
    scoring_version: str = "phase12-v1"

    @model_validator(mode="after")
    def scores_match_component_breakdown(self) -> "ConfidenceResult":
        if sum(item.points_awarded for item in self.components) != self.raw_score:
            raise ValueError("raw_score must equal the component points total")
        if self.internal_score > self.raw_score:
            raise ValueError("internal_score cannot exceed raw_score")
        return self


class ConfidenceScoringContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    validation_result: ValidationResult
    validated_payload: ValidatedReportPayload
    verified_assertions: list[ValidatedRegulatoryAssertion] = Field(default_factory=list)
    required_height_fields: frozenset[str] = Field(default_factory=frozenset)
    required_conflict_fields: frozenset[str] = Field(default_factory=frozenset)
    ignored_external_assertion_count: int = Field(default=0, ge=0)


class ConfidenceScoringConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    profile: ConfidenceProfile = ConfidenceProfile.DEVELOPMENT_ENVELOPE
    required_height_fields: frozenset[str] | None = None
    parking_is_critical: bool = False


class UserFacingConfidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: ConfidenceLevel
    display_label: str
    scope_label: str
    explanation: str
    strengths: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ConfidenceAnnotatedReportPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_payload: ValidatedReportPayload
    confidence: UserFacingConfidence
