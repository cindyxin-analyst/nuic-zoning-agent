from datetime import datetime, timezone
from src.in_memory_document_retrieval import chunk_in_memory_document, search_in_memory_chunks
from src.schemas.in_memory_documents import InMemoryDocumentContent, InMemoryDocumentPart

def test_retrieval_obeys_document_and_zone_scope():
    content=InMemoryDocumentContent(document_id="plan",document_title="Plan",document_type="redevelopment_plan",source_url="https://official.test/plan.pdf",source_format="application/pdf",content_hash="x",loaded_at=datetime.now(timezone.utc),pages_or_sections=[InMemoryDocumentPart(page_index=0,page_number=1,source_locator="PDF page 1",text="ZONE 1 - Neighborhood Mixed Use\nPermitted uses include retail.\n\nZONE 2\nPermitted uses include industrial.")])
    chunks=chunk_in_memory_document(content)
    result=search_in_memory_chunks("permitted uses retail",chunks,allowed_document_ids=["plan"],zone_name="Zone 1 - Neighborhood Mixed Use")
    assert result and all("industrial" not in item["text"] for item in result)
    assert result[0]["page_number"] == 1
    assert search_in_memory_chunks("retail",chunks,allowed_document_ids=["other"]) == []


def test_zone_scope_is_inherited_by_following_pdf_pages():
    content = InMemoryDocumentContent(
        document_id="plan",
        document_title="Plan",
        document_type="redevelopment_plan",
        source_url="https://official.test/plan.pdf",
        source_format="application/pdf",
        content_hash="x",
        loaded_at=datetime.now(timezone.utc),
        pages_or_sections=[
            InMemoryDocumentPart(
                page_index=0,
                page_number=10,
                source_locator="PDF page 10",
                text="ZONE 1 - Neighborhood Mixed Use\nDevelopment standards follow.",
            ),
            InMemoryDocumentPart(
                page_index=1,
                page_number=11,
                source_locator="PDF page 11",
                text="Maximum Building Height\n45 feet / 4 stories",
            ),
            InMemoryDocumentPart(
                page_index=2,
                page_number=12,
                source_locator="PDF page 12",
                text="ZONE 2 - Commercial Center\nMaximum Building Height\n85 feet / 8 stories",
            ),
        ],
    )

    chunks = chunk_in_memory_document(content)
    zone_one = search_in_memory_chunks(
        "maximum building height stories",
        chunks,
        allowed_document_ids=["plan"],
        zone_name="Zone 1 - Neighborhood Mixed Use",
    )

    assert [item["page_number"] for item in zone_one] == [11]
    assert zone_one[0]["zone_scope_key"] == "zone:1"
    assert "85 feet" not in zone_one[0]["text"]
