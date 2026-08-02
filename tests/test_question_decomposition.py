import json

import pymupdf

from src.pdf_ingestion import extract_pdf
from src.section_chunker import (
    chunk_extracted_document,
)
from src.agent.question_decomposition import (
    filter_and_rank_evidence,
)



def test_extract_and_chunk_sample_pdf(
    tmp_path,
):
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
        "document_title": (
            "Sample Redevelopment Plan"
        ),
        "document_type": (
            "redevelopment_plan"
        ),
        "source_type": "official",
        "effective_date": "2026-01-01",
        "document_url": (
            "https://example.test/source"
        ),
        "download_url": (
            "https://example.test/sample.pdf"
        ),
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
        extracted_path.read_text(
            encoding="utf-8"
        )
    )

    assert extracted["page_count"] == 1
    assert extracted["pages"][0]["page"] == 1
    assert "65 feet" in extracted["pages"][0]["text"]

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
    
def test_irrelevant_chunks_are_removed():
    candidates = [
        {
            "chunk_id": "1",
            "section": "Boundary Map",
            "text": (
                "MAP 1: BOUNDARY MAP"
            ),
            "retrieval_score": -2.0,
        },
        {
            "chunk_id": "2",
            "section": (
                "Height and Bulk Requirements"
            ),
            "text": (
                "The maximum building height "
                "shall be 65 feet."
            ),
            "retrieval_score": -1.0,
        },
    ]

    results = filter_and_rank_evidence(
        candidates=candidates,
        required_terms=[
            "building height",
            "maximum height",
        ],
        boost_terms=[
            "maximum",
            "feet",
        ],
        top_k=3,
    )

    assert len(results) == 1
    assert results[0]["chunk_id"] == "2"


def test_no_relevant_evidence_returns_empty():
    candidates = [
        {
            "chunk_id": "1",
            "section": "Prohibited Uses",
            "text": (
                "Drive-through facilities "
                "are prohibited."
            ),
            "retrieval_score": -2.0,
        }
    ]

    results = filter_and_rank_evidence(
        candidates=candidates,
        required_terms=[
            "frontage",
            "street frontage",
            "lot width",
        ],
        boost_terms=[
            "minimum",
            "feet",
        ],
        top_k=3,
    )

    assert results == []



def test_wrong_section_is_rejected():
    candidates = [
        {
            "chunk_id": "parking-story",
            "section": (
                "Automobile Parking Requirements"
            ),
            "text": (
                "Buildings containing five stories "
                "shall provide parking spaces."
            ),
            "retrieval_score": -5.0,
        },
        {
            "chunk_id": "height-story",
            "section": (
                "Density and Height Requirements"
            ),
            "text": (
                "The maximum building height "
                "shall be five stories."
            ),
            "retrieval_score": -2.0,
        },
    ]

    results = filter_and_rank_evidence(
        candidates=candidates,
        required_terms=[
            "maximum stories",
            "number of stories",
            "story count",
            "stories",
        ],
        boost_terms=[
            "maximum",
            "height",
        ],
        preferred_sections=(
            "density and height requirements",
            "height and bulk requirements",
        ),
        forbidden_sections=(
            "automobile parking",
        ),
        require_preferred_section=True,
        top_k=2,
    )

    assert len(results) == 1
    assert (
        results[0]["chunk_id"]
        == "height-story"
    )


def test_wrong_frontage_sections_are_rejected():
    candidates = [
        {
            "chunk_id": "signage",
            "section": (
                "Signage Regulations"
            ),
            "text": (
                "Signs may be installed along "
                "the street frontage."
            ),
            "retrieval_score": -5.0,
        },
        {
            "chunk_id": "lot-width",
            "section": (
                "Lot Size and Dimension Requirements"
            ),
            "text": (
                "The minimum lot width and street "
                "frontage shall be 25 feet."
            ),
            "retrieval_score": -2.0,
        },
    ]

    results = filter_and_rank_evidence(
        candidates=candidates,
        required_terms=[
            "frontage",
            "street frontage",
            "lot width",
        ],
        boost_terms=[
            "minimum",
            "feet",
        ],
        preferred_sections=(
            "lot size and dimension requirements",
        ),
        forbidden_sections=(
            "signage",
        ),
        require_preferred_section=True,
        top_k=2,
    )

    assert len(results) == 1
    assert (
        results[0]["chunk_id"]
        == "lot-width"
    )