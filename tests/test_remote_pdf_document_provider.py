import pymupdf

from src.remote_pdf_document_provider import parse_remote_pdf_bytes


def _pdf_bytes() -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "ZONE 1 DEVELOPMENT STANDARDS")
    page.insert_text((72, 100), "Lot Area | Maximum Stories | Maximum Height")
    page.insert_text((72, 120), "4,000-8,999 | 5 | 55 feet")
    data = document.tobytes()
    document.close()
    return data


def test_pdf_pages_are_one_based_and_blocks_keep_coordinates():
    result = parse_remote_pdf_bytes(
        document_id="official-plan",
        title="Official Plan",
        official_url="https://example.gov/plan.pdf",
        pdf_bytes=_pdf_bytes(),
    )
    assert result.page_count == 1
    assert result.pages[0].page_index == 0
    assert result.pages[0].pdf_page_number == 1
    assert result.pages[0].text_blocks
    assert len(result.pages[0].text_blocks[0].bounding_box) == 4
    assert result.checksum


def test_pdf_parser_does_not_persist_source_bytes(tmp_path):
    before = list(tmp_path.iterdir())
    parse_remote_pdf_bytes(
        document_id="official-plan",
        title="Official Plan",
        official_url="https://example.gov/plan.pdf",
        pdf_bytes=_pdf_bytes(),
    )
    assert list(tmp_path.iterdir()) == before


def test_image_only_pdf_uses_in_memory_ocr_fallback():
    document = pymupdf.open()
    document.new_page()
    data = document.tobytes()
    document.close()
    calls = []

    def fake_ocr(_png: bytes, page_index: int):
        calls.append(page_index)
        return [("ZONE 2: MIXED USE", (10, 10, 200, 40))]

    result = parse_remote_pdf_bytes(
        document_id="scan",
        title="Scanned Plan",
        official_url="https://example.gov/scan.pdf",
        pdf_bytes=data,
        ocr_engine=fake_ocr,
    )
    assert result.has_text_layer is False
    assert calls == [0]
    assert result.pages[0].normalized_text == "ZONE 2: MIXED USE"
    assert result.pages[0].text_blocks[0].extraction_method == "ocr"
    assert result.pages[0].pdf_page_number == 1
