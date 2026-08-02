from __future__ import annotations

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field, computed_field

class DocumentAcquisitionMode(str, Enum):
    AUTO = "auto"
    LOCAL_INDEX = "local_index"
    REMOTE_MEMORY = "remote_memory"

class InMemoryDocumentPart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_index: int | None = None
    page_number: int | None = None
    section_id: str | None = None
    section_title: str | None = None
    section_path: list[str] = Field(default_factory=list)
    source_locator: str
    text: str
    detected_headings: list[str] = Field(default_factory=list)
    table_data: list[list[list[str]]] = Field(default_factory=list)
    table_extraction_status: str = "unavailable"

class InMemoryDocumentContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    document_title: str
    document_type: str
    source_url: str
    source_format: str
    content_hash: str
    loaded_at: datetime
    pages_or_sections: list[InMemoryDocumentPart]
    persisted_to_disk: bool = False

    @computed_field
    @property
    def page_count(self) -> int:
        return len(self.pages_or_sections)

class InMemoryDocumentChunk(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chunk_id: str
    document_id: str
    document_title: str
    document_type: str
    page_index: int | None = None
    page_number: int | None = None
    page_label: str | None = None
    section_id: str | None = None
    section_title: str | None = None
    section_path: list[str] = Field(default_factory=list)
    zone_scope: str | None = None
    zone_scope_key: str | None = None
    source_url: str
    source_locator: str
    text: str
    content_hash: str

class DocumentAcquisitionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    document_title: str
    acquisition_method: str
    content_loaded: bool
    persisted_to_disk: bool = False
    source_format: str | None = None
    source_url: str | None = None
    content_hash: str | None = None
    loaded_at: datetime | None = None
    page_or_section_count: int = 0
    chunk_count: int = 0
    error: str | None = None

    @computed_field
    @property
    def page_count(self) -> int:
        return self.page_or_section_count
