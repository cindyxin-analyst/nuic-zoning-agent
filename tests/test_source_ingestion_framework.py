from __future__ import annotations

import pymupdf

from src.schemas.source_ingestion import PdfTextLayerQuality
from src.source_ingestion import (
    NativePdfProvider,
    ScannedPdfOcrProvider,
    detect_pdf_text_layer_quality,
)


def _pdf_with_text(text: str = "SECTION 1\nMaximum height is 45 feet.") -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), text, fontsize=12)
    data = document.tobytes()
    document.close()
    return data


def _image_only_pdf() -> bytes:
    image_document = pymupdf.open()
    image_page = image_document.new_page(width=200, height=200)
    image_page.draw_rect((0, 0, 200, 200), color=(0, 0, 0), fill=(1, 1, 1))
    pixmap = image_page.get_pixmap()
    image_document.close()
    document = pymupdf.open()
    page = document.new_page(width=200, height=200)
    page.insert_image(page.rect, pixmap=pixmap)
    data = document.tobytes()
    document.close()
    return data


def test_native_provider_preserves_layout_and_hides_internal_url():
    result = NativePdfProvider().parse(
        source_id="source", document_id="doc", title="Plan",
        internal_retrieval_url="https://official.example/plan.pdf",
        pdf_bytes=_pdf_with_text(),
    )
    assert result.pages[0].blocks[0].bounding_box
    assert result.pages[0].blocks[0].font_size == 12
    assert result.pages[0].pdf_page_number == 1
    assert "internal_retrieval_url" not in result.model_dump(mode="json")


def test_image_only_detection_and_ocr_fallback_with_numeric_review():
    data = _image_only_pdf()
    assert detect_pdf_text_layer_quality(data) is PdfTextLayerQuality.IMAGE_ONLY
    calls: list[int] = []

    def ocr(_png: bytes, page_index: int):
        calls.append(page_index)
        return [{
            "text": "45 feet",
            "bounding_box": (1, 2, 30, 12),
            "confidence": 0.80,
        }]

    result = ScannedPdfOcrProvider(ocr).parse(
        source_id="scan", document_id="scan-doc", title="Scanned plan",
        internal_retrieval_url=None, pdf_bytes=data,
    )
    assert calls == [0]
    assert result.pages[0].suspected_numeric_errors == ["45 feet"]
    assert result.metadata["ocr_review_required"] is True
    assert result.sections[0].text == "45 feet"
