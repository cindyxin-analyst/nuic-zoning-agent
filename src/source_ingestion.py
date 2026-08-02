from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
import re
from typing import Any

import pymupdf

from src.remote_pdf_document_provider import parse_remote_pdf_bytes
from src.schemas.remote_pdf import RemotePdfDocument
from src.schemas.source_ingestion import (
    ExtractedTable,
    Heading,
    OcrWord,
    PdfPage,
    PdfTextLayerQuality,
    SourceDocument,
    SourceSection,
    SourceType,
    TextBlock,
)


OCR_CRITICAL_TOKEN = re.compile(
    r"(?:\d+(?:\.\d+)?\s*(?:%|feet|foot|ft|stories?)|\b(?:section|§)\s*[\w.-]+)",
    re.IGNORECASE,
)


def detect_pdf_text_layer_quality(document: bytes | RemotePdfDocument) -> PdfTextLayerQuality:
    """Classify the whole document conservatively using text and page-layout signals."""
    if isinstance(document, RemotePdfDocument):
        if not document.pages:
            return PdfTextLayerQuality.UNKNOWN
        counts = [len(re.sub(r"\s+", "", page.raw_text)) for page in document.pages]
        blocks = [len(page.text_blocks) for page in document.pages]
        invalid = sum(
            1 for page in document.pages for char in page.raw_text
            if not char.isprintable() and not char.isspace()
        )
        total = sum(len(page.raw_text) for page in document.pages)
        image_coverage = [0.0] * len(document.pages)
    else:
        try:
            pdf = pymupdf.open(stream=document, filetype="pdf")
        except Exception:
            return PdfTextLayerQuality.UNKNOWN
        try:
            counts, blocks, image_coverage, invalid, total = [], [], [], 0, 0
            for page in pdf:
                text = page.get_text("text")
                counts.append(len(re.sub(r"\s+", "", text)))
                blocks.append(len(page.get_text("blocks")))
                invalid += sum(
                    1 for char in text
                    if not char.isprintable() and not char.isspace()
                )
                total += len(text)
                page_area = max(float(page.rect.width * page.rect.height), 1.0)
                covered = 0.0
                for image in page.get_images(full=True):
                    try:
                        for rect in page.get_image_rects(image[0]):
                            covered += float(rect.width * rect.height)
                    except Exception:
                        continue
                image_coverage.append(min(covered / page_area, 1.0))
        finally:
            pdf.close()
    page_count = len(counts)
    blank_ratio = sum(count < 20 for count in counts) / max(page_count, 1)
    invalid_ratio = invalid / max(total, 1)
    effective_average = sum(counts) / max(page_count, 1)
    block_average = sum(blocks) / max(page_count, 1)
    image_average = sum(image_coverage) / max(page_count, 1)
    if effective_average < 10 and blank_ratio >= 0.8 and (image_average >= 0.2 or not total):
        return PdfTextLayerQuality.IMAGE_ONLY
    if effective_average >= 80 and blank_ratio <= 0.2 and block_average >= 2 and invalid_ratio < 0.02:
        return PdfTextLayerQuality.TEXT_LAYER_GOOD
    if effective_average >= 10 or blank_ratio < 0.8:
        return PdfTextLayerQuality.TEXT_LAYER_PARTIAL
    return PdfTextLayerQuality.UNKNOWN


def _font_weight(span: dict[str, Any]) -> str:
    font = str(span.get("font") or "").casefold()
    flags = int(span.get("flags") or 0)
    return "bold" if "bold" in font or flags & 16 else "normal"


def _layout_page(page: Any, page_index: int, document_id: str) -> PdfPage:
    page_dict = page.get_text("dict", sort=True)
    blocks: list[TextBlock] = []
    headings: list[Heading] = []
    layout_lines: list[str] = []
    sizes: list[float] = []
    order = 0
    for raw_block in page_dict.get("blocks", []):
        if raw_block.get("type") != 0:
            continue
        line_texts: list[str] = []
        block_spans: list[dict[str, Any]] = []
        for line in raw_block.get("lines", []):
            spans = line.get("spans", [])
            text = "".join(str(span.get("text") or "") for span in spans).strip()
            if text:
                line_texts.append(text)
                block_spans.extend(spans)
                sizes.extend(float(span.get("size") or 0) for span in spans)
        text = "\n".join(line_texts)
        if not text:
            continue
        bbox = tuple(float(value) for value in raw_block["bbox"])
        font_size = max((float(span.get("size") or 0) for span in block_spans), default=None)
        weight = "bold" if any(_font_weight(span) == "bold" for span in block_spans) else "normal"
        blocks.append(TextBlock(
            text=text, bounding_box=bbox, block_number=int(raw_block.get("number", order)),
            reading_order=order, font_size=font_size, font_weight=weight,
        ))
        layout_lines.append(text)
        order += 1
    body_size = sorted(sizes)[len(sizes) // 2] if sizes else 0
    for block in blocks:
        first = block.text.splitlines()[0]
        if len(first) <= 140 and (
            (block.font_size or 0) >= body_size * 1.18
            or block.font_weight == "bold"
            or first.isupper()
        ):
            headings.append(Heading(
                text=first,
                level=1 if (block.font_size or 0) >= body_size * 1.4 else 2,
                bounding_box=block.bounding_box,
                font_size=block.font_size,
            ))
    tables: list[ExtractedTable] = []
    try:
        for index, table in enumerate(page.find_tables().tables):
            cells = [[None if cell is None else " ".join(str(cell).split()) for cell in row]
                     for row in table.extract()]
            if not cells:
                continue
            tables.append(ExtractedTable(
                table_id=f"{document_id}:p{page_index}:t{index}",
                document_id=document_id,
                title=next((block.text for block in reversed(blocks)
                            if block.bounding_box[3] <= float(table.bbox[1])), None),
                page_index=page_index,
                pdf_page_number=page_index + 1,
                headers=[str(cell or "") for cell in cells[0]],
                rows=cells[1:],
                raw_text="\n".join(" | ".join(str(cell or "") for cell in row) for row in cells),
                bounding_box=tuple(float(value) for value in table.bbox),
                extraction_method="pymupdf_find_tables",
                confidence=0.9,
            ))
    except Exception:
        pass
    raw_text = page.get_text("text", sort=True).strip()
    return PdfPage(
        page_index=page_index,
        pdf_page_number=page_index + 1,
        printed_page_label=(page.get_label() or None),
        raw_text=raw_text,
        layout_text="\n".join(layout_lines),
        blocks=blocks,
        headings=headings,
        tables=tables,
        extraction_confidence=0.95 if raw_text else 0.0,
    )


class NativePdfProvider:
    """Layout-aware adapter over the existing in-memory PDF boundary."""

    def parse(self, *, source_id: str, document_id: str, title: str,
              internal_retrieval_url: str | None, pdf_bytes: bytes) -> SourceDocument:
        legacy = parse_remote_pdf_bytes(
            document_id=document_id,
            title=title,
            official_url=internal_retrieval_url or "",
            pdf_bytes=pdf_bytes,
        )
        pdf = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        try:
            pages = [_layout_page(page, index, document_id) for index, page in enumerate(pdf)]
        finally:
            pdf.close()
        sections = [
            SourceSection(
                section_id=f"{document_id}:p{page.page_index}",
                heading=page.headings[0].text if page.headings else None,
                section_path=[heading.text for heading in page.headings[:3]],
                page_indexes=[page.page_index],
                text=page.layout_text,
            )
            for page in pages
        ]
        return SourceDocument(
            source_id=source_id,
            document_id=document_id,
            title=title,
            source_type=SourceType.NATIVE_PDF,
            internal_retrieval_url=internal_retrieval_url,
            checksum=legacy.checksum,
            retrieved_at=legacy.retrieved_at,
            page_count=len(pages),
            sections=sections,
            tables=[table for page in pages for table in page.tables],
            pages=pages,
            metadata={"text_layer_quality": detect_pdf_text_layer_quality(pdf_bytes).value},
        )


class ScannedPdfOcrProvider:
    """Optional OCR strategy. The injected engine keeps production updates reviewable."""

    def __init__(self, ocr_engine: Callable[[bytes, int], list[dict[str, Any]]]) -> None:
        self.ocr_engine = ocr_engine

    def parse(self, *, source_id: str, document_id: str, title: str,
              internal_retrieval_url: str | None, pdf_bytes: bytes) -> SourceDocument:
        quality = detect_pdf_text_layer_quality(pdf_bytes)
        if quality not in {PdfTextLayerQuality.TEXT_LAYER_PARTIAL, PdfTextLayerQuality.IMAGE_ONLY}:
            return NativePdfProvider().parse(
                source_id=source_id, document_id=document_id, title=title,
                internal_retrieval_url=internal_retrieval_url, pdf_bytes=pdf_bytes,
            )
        pdf = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        pages: list[PdfPage] = []
        try:
            for index, page in enumerate(pdf):
                png = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).tobytes("png")
                raw_words = self.ocr_engine(png, index)
                words: list[OcrWord] = []
                for raw in raw_words:
                    text = str(raw["text"])
                    confidence = float(raw.get("confidence", 0))
                    critical = bool(OCR_CRITICAL_TOKEN.search(text))
                    low = confidence < (0.92 if critical else 0.75)
                    words.append(OcrWord(
                        text=text,
                        bounding_box=tuple(float(value) for value in raw["bounding_box"]),
                        confidence=confidence,
                        low_confidence=low,
                        suspected_numeric_error=critical and low,
                    ))
                text = " ".join(word.text for word in words)
                pages.append(PdfPage(
                    page_index=index, pdf_page_number=index + 1,
                    printed_page_label=page.get_label() or None,
                    raw_text=text, layout_text=text,
                    blocks=[TextBlock(
                        text=word.text, bounding_box=word.bounding_box,
                        block_number=word_index, reading_order=word_index,
                        extraction_method="ocr", confidence=word.confidence,
                    ) for word_index, word in enumerate(words)],
                    ocr_words=words,
                    low_confidence_tokens=[word.text for word in words if word.low_confidence],
                    suspected_numeric_errors=[
                        word.text for word in words if word.suspected_numeric_error
                    ],
                    extraction_confidence=(
                        sum(word.confidence for word in words) / len(words) if words else 0
                    ),
                ))
        finally:
            pdf.close()
        return SourceDocument(
            source_id=source_id, document_id=document_id, title=title,
            source_type=SourceType.SCANNED_PDF,
            internal_retrieval_url=internal_retrieval_url,
            checksum=sha256(pdf_bytes).hexdigest(),
            retrieved_at=legacy_now(),
            page_count=len(pages),
            sections=[SourceSection(
                section_id=f"{document_id}:p{page.page_index}",
                page_indexes=[page.page_index], text=page.layout_text,
            ) for page in pages],
            pages=pages,
            metadata={"text_layer_quality": quality.value, "ocr_review_required": any(
                page.suspected_numeric_errors for page in pages
            )},
        )


def legacy_now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)

