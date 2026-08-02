from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RegulatoryRule(BaseModel):
    """A single substantive rule and its complete source lineage."""

    model_config = ConfigDict(extra="allow")

    rule_id: str
    rule_type: str
    value: Any
    source_document_id: str
    source_page: int | None = None
    source_section: str | None = None
    source_text_excerpt: str | None = None
    authority_level: str
    document_type: str
    effective_date: date | None = None
    valid_as_of: date | None = None
    valid_from: date | None = None
    valid_to: date | None = None
    spatial_scope: str | None = None
    rule_status: str = "current"
    superseded_rule_id: str | None = None
    amendment_document_id: str | None = None
    supersedes_document_ids: list[str] = Field(default_factory=list)
    is_current: bool = True


class RegulatoryConflict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_type: str
    candidate_values: list[Any]
    candidate_sources: list[str]
    conflict_reason: str
    resolution_status: str


class RegulatoryPrecedenceResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected_rules: dict[str, RegulatoryRule] = Field(default_factory=dict)
    conflicts: list[RegulatoryConflict] = Field(default_factory=list)
    excluded_rule_ids: list[str] = Field(default_factory=list)
    status: str
    review_message: str | None = None


class ProceduralRequirement(BaseModel):
    """MLUL/approval procedure kept separate from dimensional standards."""

    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    requirement_type: str
    description: str
    board_jurisdiction: str | None = None
    planning_board: bool | None = None
    zoning_board: bool | None = None
    site_plan: bool | None = None
    subdivision: bool | None = None
    c_variance: bool | None = None
    d_variance: bool | None = None
    notice_requirements: list[str] = Field(default_factory=list)
    public_hearing: bool | None = None
    agency_referrals: list[str] = Field(default_factory=list)
    approval_expiration: str | None = None
    appeal_path: str | None = None
    source_document_id: str
    source_page: int | None = None
    source_section: str | None = None
    effective_date: date | None = None
    valid_as_of: date | None = None
    rule_status: str = "current"

    @model_validator(mode="before")
    @classmethod
    def reject_dimensional_fields(cls, value: Any) -> Any:
        if isinstance(value, dict):
            dimensional = {
                "height", "height_ft", "max_height_ft", "stories", "max_stories",
                "setback", "front_setback_ft", "rear_setback_ft", "side_setback_ft",
            }
            found = dimensional.intersection(value)
            if found:
                raise ValueError(
                    "ProceduralRequirement cannot contain dimensional fields: "
                    + ", ".join(sorted(found))
                )
        return value
