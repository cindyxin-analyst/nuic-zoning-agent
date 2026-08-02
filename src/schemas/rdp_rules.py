from __future__ import annotations

from enum import Enum
from pydantic import BaseModel, ConfigDict, Field

class RdpRuleTopic(str, Enum):
    GENERAL="general"
    PRINCIPAL_PERMITTED_USES="principal_permitted_uses"
    CONDITIONAL_USES="conditional_uses"
    PROHIBITED_USES="prohibited_uses"
    MAXIMUM_BUILDING_HEIGHT="maximum_building_height"
    MAXIMUM_STORIES="maximum_stories"
    MINIMUM_FRONT_YARD="minimum_front_yard"
    MINIMUM_SIDE_YARD="minimum_side_yard"
    MINIMUM_REAR_YARD="minimum_rear_yard"
    MAXIMUM_BUILDING_COVERAGE="maximum_building_coverage"
    MAXIMUM_LOT_COVERAGE="maximum_lot_coverage"
    FLOOR_AREA_RATIO="floor_area_ratio"
    RESIDENTIAL_DENSITY="residential_density"
    MINIMUM_LOT_AREA="minimum_lot_area"
    MINIMUM_LOT_WIDTH="minimum_lot_width"
    PARKING="parking"
    LOADING="loading"
    ACCESSORY_USES="accessory_uses"
    ACCESSORY_STRUCTURES="accessory_structures"
    SITE_PLAN_REVIEW="site_plan_review"
    PLANNING_BOARD_REVIEW="planning_board_review"
    VARIANCE_OR_DEVIATION="variance_or_deviation"
    OTHER_PROCEDURES="other_procedures"
    HISTORIC_REQUIREMENTS="historic_requirements"
    OVERLAY_REQUIREMENTS="overlay_requirements"

class RdpDevelopmentRule(BaseModel):
    model_config=ConfigDict(extra="forbid")
    topic: RdpRuleTopic
    value: str
    normalized_value: float | None = None
    units: str | None = None
    minimum_or_maximum: str | None = None
    conditions: list[str] = Field(default_factory=list)
    exceptions: list[str] = Field(default_factory=list)
    zone_scope: str | None = None
    subdistrict_scope: str | None = None
    document_id: str
    page_number: int
    section_or_heading: str | None = None
    source_indexes: list[str] = Field(min_length=1)
    extraction_method: str = "deterministic_text"
    validation_status: str = "source_supported"

class RdpRuleExtractionResult(BaseModel):
    model_config=ConfigDict(extra="forbid")
    topic: RdpRuleTopic
    rules: list[RdpDevelopmentRule] = Field(default_factory=list)
    diagnostics: list[str] = Field(default_factory=list)
