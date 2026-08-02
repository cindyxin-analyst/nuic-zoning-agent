from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class BaseZoningTopic(str, Enum):
    DEFINITIONS = "definitions"
    PRINCIPAL_PERMITTED_USES = "principal_permitted_uses"
    CONDITIONAL_USES = "conditional_uses"
    PROHIBITED_USES = "prohibited_uses"
    ACCESSORY_USES = "accessory_uses"
    ACCESSORY_STRUCTURES = "accessory_structures"
    BUILDING_HEIGHT = "building_height"
    MAXIMUM_STORIES = "maximum_stories"
    SETBACKS = "setbacks"
    BUILDING_COVERAGE = "building_coverage"
    LOT_SIZE = "lot_size"
    PARKING = "parking"
    LOADING = "loading"
    SIGNAGE = "signage"
    LANDSCAPING = "landscaping"
    NONCONFORMING = "nonconforming"
    NONCONFORMING_USE = "nonconforming_use"
    NONCONFORMING_STRUCTURE = "nonconforming_structure"
    NONCONFORMING_LOT = "nonconforming_lot"
    PROCEDURES = "procedures"
    ZONING_PERMIT = "zoning_permit"
    SITE_PLAN_REVIEW = "site_plan_review"
    CONDITIONAL_USE_APPROVAL = "conditional_use_approval"
    VARIANCE = "variance"
    HISTORIC_REQUIREMENTS = "historic_requirements"
    OVERLAY_REQUIREMENTS = "overlay_requirements"
    GENERAL_DEVELOPMENT_CONSTRAINTS = "general_development_constraints"


class SectionRole(str, Enum):
    CONTROLLING_DISTRICT_RULE = "controlling_district_rule"
    GENERAL_DEFINITION = "general_definition"
    GENERAL_SUPPLEMENT = "general_supplement"
    PARKING_RULE = "parking_rule"
    ACCESSORY_RULE = "accessory_rule"
    NONCONFORMING_RULE = "nonconforming_rule"
    PROCEDURE_RULE = "procedure_rule"
    OVERLAY_RULE = "overlay_rule"
    HISTORIC_RULE = "historic_rule"
    ADVISORY_ONLY = "advisory_only"


class DistrictType(str, Enum):
    RESIDENTIAL = "residential"
    COMMERCIAL = "commercial"
    MIXED_USE = "mixed_use"
    INDUSTRIAL = "industrial"
    INSTITUTIONAL = "institutional"
    SPECIAL = "special"
    HISTORIC_BASE_ZONE = "historic_base_zone"
    UNKNOWN = "unknown"


class DistrictReadiness(str, Enum):
    READY = "ready"
    PARTIAL = "partial"
    BLOCKED = "blocked"


class TopicReadinessStatus(str, Enum):
    READY = "ready"
    PARTIAL = "partial"
    NOT_APPLICABLE = "not_applicable"
    BLOCKED_MISSING_SECTION = "blocked_missing_section"
    BLOCKED_MISSING_EVIDENCE = "blocked_missing_evidence"
    BLOCKED_CURRENCY = "blocked_currency"
    REQUIRES_PROJECT_DETAILS = "requires_project_details"


class SectionBinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_id: str
    role: SectionRole


class BaseZoningDistrictDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical_zone_code: str
    official_name: str
    gis_values: list[str]
    aliases: list[str] = Field(default_factory=list)
    ordinance_section_ids: list[str]
    district_type: DistrictType
    active_status: str = "active"
    production_status: DistrictReadiness = DistrictReadiness.PARTIAL
    source_locators: list[str] = Field(default_factory=list)
    production_fixture_id: str | None = None


class ScopedTopicRetrievalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    district: str
    topic: BaseZoningTopic
    assertion_types: list[str] = Field(default_factory=list)
    allowed_section_ids: list[str] = Field(default_factory=list)
    section_roles: dict[str, SectionRole] = Field(default_factory=dict)
    scope_fallback_used: bool = False
    diagnostics: list[str] = Field(default_factory=list)


class TopicEvidenceBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic: BaseZoningTopic
    request: ScopedTopicRetrievalRequest
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    answer_status: str
    readiness: TopicReadinessStatus = TopicReadinessStatus.READY
    answer: str | None = None
    requires_project_details: bool = False
    document_ids: list[str] = Field(default_factory=list)
    section_ids: list[str] = Field(default_factory=list)
    source_indexes: list[int] = Field(default_factory=list)
    currency_status: str | None = None
    valid_as_of: str | None = None
    audit_as_of: str | None = None
    blocking_diagnostics: list[str] = Field(default_factory=list)
    reconciliation: dict[str, Any] | None = None
    diagnostics: list[str] = Field(default_factory=list)


class DistrictTopicReadiness(BaseModel):
    model_config = ConfigDict(extra="forbid")

    district: str
    topic: BaseZoningTopic
    readiness: TopicReadinessStatus
    section_ids: list[str] = Field(default_factory=list)
    evidence_ready: bool = False
    indexed: bool = False
    notes: list[str] = Field(default_factory=list)


class BaseZoningReadinessMatrix(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    districts: list[str]
    topics: list[BaseZoningTopic]
    entries: list[DistrictTopicReadiness]
    overall_status: DistrictReadiness
    blockers: list[str] = Field(default_factory=list)


class BaseZoningQuestionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    original_question: str
    intent: str
    district: str
    subquestions: list[str]
    topic_categories: list[BaseZoningTopic]
    required_section_scopes: dict[str, list[str]] = Field(default_factory=dict)
    optional_section_scopes: dict[str, list[str]] = Field(default_factory=dict)
    property_fact_dependencies: list[str] = Field(default_factory=list)


class BaseZoningAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address: str | None = None
    district: str
    applicable_document_ids: list[str]
    question_plan: BaseZoningQuestionPlan
    topic_bundles: list[TopicEvidenceBundle]
    aggregate_sections: dict[str, list[str]]
    readiness_matrix: BaseZoningReadinessMatrix | None = None
    unresolved_topics: list[str] = Field(default_factory=list)
    diagnostics: list[str] = Field(default_factory=list)
