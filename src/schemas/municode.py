from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MunicodeSection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    node_id: str
    chapter: str
    article: str | None = None
    section_identifier: str
    heading: str
    subsection_path: list[str] = Field(default_factory=list)
    full_text: str
    official_url: str = Field(exclude=True)
    official_locator: str
    retrieved_at: datetime
    code_version: str | None = None
    amendment_history: list[str] = Field(default_factory=list)
    cross_references: list[str] = Field(default_factory=list)


class LdoDistrictBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    district: str
    district_name: str
    controlling_sections: list[MunicodeSection]
    cross_referenced_sections: list[MunicodeSection] = Field(default_factory=list)
    code_version: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    checksum: str
    retrieved_at: datetime
    refresh_policy: str = "Refresh derived content when version metadata or checksum changes."
