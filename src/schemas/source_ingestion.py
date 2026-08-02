from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


BoundingBox = tuple[float, float, float, float]


class SourceType(str, Enum):
    NATIVE_PDF = "native_pdf"
    SCANNED_PDF = "scanned_pdf"
    WEBSITE = "website"
    MUNICODE = "municode"
    HTML = "html"
    DOCX = "docx"
    IMAGE = "image"
    ARCGIS = "arcgis"
    MAP = "map"


class PdfTextLayerQuality(str, Enum):
    TEXT_LAYER_GOOD = "text_layer_good"
    TEXT_LAYER_PARTIAL = "text_layer_partial"
    IMAGE_ONLY = "image_only"
    UNKNOWN = "unknown"


class TextBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    bounding_box: BoundingBox
    block_number: int
    reading_order: int
    font_size: float | None = None
    font_weight: str | None = None
    extraction_method: str = "text_layer"
    confidence: float = Field(default=1.0, ge=0, le=1)


class Heading(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    level: int = Field(ge=1)
    bounding_box: BoundingBox | None = None
    font_size: float | None = None


class OcrWord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    bounding_box: BoundingBox
    confidence: float = Field(ge=0, le=1)
    low_confidence: bool = False
    suspected_numeric_error: bool = False


class ExtractedTable(BaseModel):
    model_config = ConfigDict(extra="forbid")
    table_id: str
    document_id: str
    section_id: str | None = None
    zone_id: str | None = None
    title: str | None = None
    page_index: int = Field(ge=0)
    pdf_page_number: int = Field(ge=1)
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str | None]] = Field(default_factory=list)
    raw_text: str
    bounding_box: BoundingBox | None = None
    extraction_method: str
    confidence: float = Field(ge=0, le=1)
    conditions: list[str] = Field(default_factory=list)


class SourceImage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image_id: str
    page_index: int | None = None
    bounding_box: BoundingBox | None = None
    caption: str | None = None
    checksum: str | None = None


class PdfPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_index: int = Field(ge=0)
    pdf_page_number: int = Field(ge=1)
    printed_page_label: str | None = None
    raw_text: str
    layout_text: str
    blocks: list[TextBlock] = Field(default_factory=list)
    headings: list[Heading] = Field(default_factory=list)
    tables: list[ExtractedTable] = Field(default_factory=list)
    images: list[SourceImage] = Field(default_factory=list)
    ocr_words: list[OcrWord] = Field(default_factory=list)
    low_confidence_tokens: list[str] = Field(default_factory=list)
    suspected_numeric_errors: list[str] = Field(default_factory=list)
    extraction_confidence: float = Field(ge=0, le=1)


class SourceSection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    section_id: str
    heading: str | None = None
    section_path: list[str] = Field(default_factory=list)
    page_indexes: list[int] = Field(default_factory=list)
    text: str
    cross_references: list[str] = Field(default_factory=list)


class SourceDocument(BaseModel):
    """Versioned internal ingestion schema; public report schemas are unchanged."""

    model_config = ConfigDict(extra="forbid")
    schema_version: str = "source-document-v1"
    source_id: str
    document_id: str
    title: str
    source_type: SourceType
    internal_retrieval_url: str | None = Field(default=None, exclude=True)
    effective_date: date | None = None
    adoption_status: str | None = None
    current_as_of: date | None = None
    checksum: str
    retrieved_at: datetime
    page_count: int | None = None
    sections: list[SourceSection] = Field(default_factory=list)
    tables: list[ExtractedTable] = Field(default_factory=list)
    images: list[SourceImage] = Field(default_factory=list)
    pages: list[PdfPage] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class WebCodeSection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    node_id: str
    code_title: str
    chapter: str
    article: str | None = None
    section_identifier: str
    heading: str
    subsection_path: list[str] = Field(default_factory=list)
    full_text: str
    lists: list[Any] = Field(default_factory=list)
    tables: list[ExtractedTable] = Field(default_factory=list)
    cross_references: list[str] = Field(default_factory=list)
    version: str | None = None
    amendment_history: list[str] = Field(default_factory=list)
    checksum: str
    retrieved_at: datetime
