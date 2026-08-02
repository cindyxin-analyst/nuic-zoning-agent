from __future__ import annotations
import pymupdf
import pytest
from src.document_resolver import load_registry
from src.official_document_memory_loader import (OfficialDocumentTooLargeError, OfficialSourceSecurityError, clear_official_document_memory_cache, load_official_document_in_memory)
from src.schemas.documents import ApplicableDocument, DocumentType

class Response:
    def __init__(self,data,content_type="application/pdf",url=None): self.content=data; self.headers={"Content-Type":content_type,"Content-Length":str(len(data))}; self.url=url
    def raise_for_status(self): pass
    def iter_content(self,_): yield self.content
    def close(self): pass
class Session:
    def __init__(self,response): self.response=response
    def get(self,*args,**kwargs): self.response.url=self.response.url or args[0]; return self.response
@pytest.fixture(autouse=True)
def _clear_cache():
    clear_official_document_memory_cache(); yield; clear_official_document_memory_cache()
def _document(url): return ApplicableDocument(document_id="jackson_hill_rdp",document_type=DocumentType.REDEVELOPMENT_PLAN,title="Jackson Hill",applicability="test",priority=1,source_role="primary",source_url=url,source_format="pdf")
def _pdf():
    doc=pymupdf.open(); page=doc.new_page(); page.insert_text((72,72),"Neighborhood Mixed Use permitted uses"); data=doc.tobytes(); doc.close(); return data
def test_pdf_is_parsed_from_memory_with_real_page_locator():
    url=load_registry()["documents"]["jackson_hill_rdp"]["download_url"]
    result=load_official_document_in_memory(_document(url),session=Session(Response(_pdf())))
    assert result.persisted_to_disk is False
    assert result.pages_or_sections[0].page_index == 0
    assert result.pages_or_sections[0].source_locator == "PDF page 1"
def test_unregistered_source_is_rejected():
    with pytest.raises(OfficialSourceSecurityError): load_official_document_in_memory(_document("https://example.com/plan.pdf"),session=Session(Response(_pdf())))
def test_declared_oversize_is_rejected(monkeypatch):
    url=load_registry()["documents"]["jackson_hill_rdp"]["download_url"]; response=Response(_pdf()); response.headers["Content-Length"]=str(100_000_000)
    with pytest.raises(OfficialDocumentTooLargeError): load_official_document_in_memory(_document(url),session=Session(response))
