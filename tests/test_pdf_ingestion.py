import json

import pymupdf

from src.pdf_ingestion import extract_pdf
from src.section_chunker import chunk_extracted_document


def test_extract_and_chunk_sample_pdf(tmp_path):
    pdf_path = tmp_path / "sample.pdf"

    pdf = pymupdf.open()
    page = pdf.new_page()

    page.insert_text(
        (72, 72),
        "ZONE 1 - NEIGHBORHOOD MIXED USE",
        fontsize=16,
    )

    page.insert_text(
        (72, 110),
        "BULK STANDARDS",
        fontsize=14,
    )

    page.insert_text(
        (72, 145),
        "Maximum building height is 65 feet.",
        fontsize=10,
    )

    page.insert_text(
        (72, 170),
        "The minimum rear yard setback is 20 feet.",
        fontsize=10,
    )

    pdf.save(str(pdf_path))
    pdf.close()

    document = {
        "document_title": "Sample Redevelopment Plan",
        "document_type": "redevelopment_plan",
        "source_type": "official",
        "effective_date": "2026-01-01",
        "document_url": "https://example.test/source",
        "download_url": "https://example.test/sample.pdf",
        "local_path": str(pdf_path),
    }

    extracted_path = tmp_path / "sample.json"

    extract_pdf(
        document_id="sample_plan",
        document=document,
        pdf_path=pdf_path,
        output_path=extracted_path,
    )

    extracted = json.loads(
        extracted_path.read_text(encoding="utf-8")
    )

    assert extracted["page_count"] == 1
    assert extracted["pages"][0]["page"] == 1

    assert (
        "65 feet"
        in extracted["pages"][0]["text"]
    )

    chunks_path = tmp_path / "sample.jsonl"

    chunks = chunk_extracted_document(
        extracted_path=extracted_path,
        output_path=chunks_path,
    )

    assert chunks

    assert any(
        "bulk standards"
        in chunk["section"].casefold()
        for chunk in chunks
    )

    assert any(
        "65 feet" in chunk["text"]
        for chunk in chunks
    )