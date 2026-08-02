from __future__ import annotations
from pathlib import Path
import os
import pymupdf
import pytest
from src.document_resolver import load_registry
from src.official_document_memory_loader import clear_official_document_memory_cache, load_official_document_in_memory, official_document_memory_cache_info
from src.schemas.documents import ApplicableDocument, DocumentType

class Response:
    def __init__(self,data,url): self.content=data; self.url=url; self.headers={"Content-Type":"application/pdf"}; self.history=[]
    def raise_for_status(self): pass
    def iter_content(self,_): yield self.content
    def close(self): pass
class CountingSession:
    def __init__(self,response): self.response=response; self.calls=0
    def get(self,*args,**kwargs): self.calls+=1; return self.response

def _pdf():
    pdf=pymupdf.open(); page=pdf.new_page(); page.insert_text((72,72),"ZONE 3 - Commercial Center\nMaximum building height is 80 feet."); data=pdf.tobytes(); pdf.close(); return data
def _document():
    url=load_registry()["documents"]["journal_square_2060_rdp"]["download_url"]
    return ApplicableDocument(document_id="journal_square_2060_rdp",document_type=DocumentType.REDEVELOPMENT_PLAN,title="Journal Square",applicability="test",priority=1,source_role="primary",source_url=url,source_format="pdf")
def test_memory_cache_avoids_refetch_and_never_writes_storage():
    clear_official_document_memory_cache(); before={item.relative_to(Path("storage")) for item in Path("storage").rglob("*") if item.is_file()}
    document=_document(); session=CountingSession(Response(_pdf(),document.source_url))
    first=load_official_document_in_memory(document,session=session); second=load_official_document_in_memory(document,session=session)
    after={item.relative_to(Path("storage")) for item in Path("storage").rglob("*") if item.is_file()}
    assert first.content_hash==second.content_hash and session.calls==1
    assert official_document_memory_cache_info()["document_count"]==1
    assert before==after and first.persisted_to_disk is False
def test_streamlit_contains_bounded_preview_and_no_property_source_link():
    source=Path("streamlit_app.py").read_text(encoding="utf-8")
    assert "Applicable Document Preview" in source
    assert "Search within document" in source and "Preview page" in source
    assert '_source_link("Open Official Source"' not in source
    assert 'pop("in_memory_document_content"' in source

@pytest.mark.skipif(os.getenv("RUN_LIVE_NETWORK_TESTS") != "1", reason="Set RUN_LIVE_NETWORK_TESTS=1")
@pytest.mark.parametrize("document_id", ["jackson_hill_rdp", "journal_square_2060_rdp"])
def test_live_registered_rdp_pdf_loads_in_memory(document_id):
    clear_official_document_memory_cache()
    record=load_registry()["documents"][document_id]
    document=ApplicableDocument(document_id=document_id,document_type=DocumentType.REDEVELOPMENT_PLAN,title=record["document_title"],applicability="live acceptance",priority=1,source_role="primary",source_url=record["download_url"],source_format="pdf")
    content=load_official_document_in_memory(document)
    assert content.pages_or_sections and content.persisted_to_disk is False
