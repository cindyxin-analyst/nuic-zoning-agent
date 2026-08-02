from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class AmendmentLegalStatus(str, Enum):
    AUTHORIZED_FOR_PREPARATION = "authorized_for_preparation"
    PLANNING_BOARD_REVIEWED = "planning_board_reviewed"
    RECOMMENDED_FOR_ADOPTION = "recommended_for_adoption"
    ADOPTED = "adopted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    SUPERSEDED = "superseded"
    NOT_ADOPTED_AS_OF = "not_adopted_as_of"
    STATUS_UNKNOWN = "status_unknown"


class AmendmentCertificationSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_title: str
    source_url: str
    source_locator: str
    verified_fact: str


class AmendmentCertification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    parent_document_id: str | None = None
    legal_status: AmendmentLegalStatus
    legal_instrument_type: str | None = None
    legal_instrument_id: str | None = None
    adoption_date: str | None = None
    effective_date: str | None = None
    affected_sections: list[str] = Field(default_factory=list)
    affected_zones: list[str] = Field(default_factory=list)
    supersedes_section_ids: list[str] = Field(default_factory=list)
    effective_for_current_rule: bool = False
    search_scope: list[str] = Field(default_factory=list)
    search_cutoff: str
    sources: list[AmendmentCertificationSource] = Field(default_factory=list)
    diagnostics: list[str] = Field(default_factory=list)
