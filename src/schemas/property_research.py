from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PropertyResearchLink(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    name: str
    description: str
    purpose: str
    category: str
    url: str
    requires_login: bool
    access_label: str
    official_or_primary_source: bool
    display_order: int
    source_type: str
    authority_level: str
    account_may_be_required: bool = False


class PropertyResearchLinksPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    links: list[PropertyResearchLink] = Field(default_factory=list)
