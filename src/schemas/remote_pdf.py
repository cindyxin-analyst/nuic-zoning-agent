from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


BoundingBox = tuple[float, float, float, float]


class TextBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    bounding_box: BoundingBox
    block_number: int
    extraction_method: str = "text_layer"


class ExtractedTable(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_index: int = Field(ge=0)
    pdf_page_number: int = Field(ge=1)
    title: str | None = None
    section_path: list[str] = Field(default_factory=list)
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    raw_text: str
    bounding_box: BoundingBox | None = None
    extraction_method: str = "pymupdf"
    confidence: str = "high"


class PdfPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_index: int = Field(ge=0)
    pdf_page_number: int = Field(ge=1)
    printed_page_label: str | None = None
    text: str
    raw_text: str = ""
    normalized_text: str = ""
    text_blocks: list[TextBlock] = Field(default_factory=list)
    tables: list[ExtractedTable] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_page_number(self) -> "PdfPage":
        if self.pdf_page_number != self.page_index + 1:
            raise ValueError("pdf_page_number must equal page_index + 1.")
        return self


class RemotePdfDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    title: str
    official_url: str
    retrieved_at: datetime
    checksum: str
    page_count: int = Field(ge=0)
    has_text_layer: bool = True
    pages: list[PdfPage] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_page_count(self) -> "RemotePdfDocument":
        if self.page_count != len(self.pages):
            raise ValueError("page_count must equal the number of parsed pages.")
        return self
