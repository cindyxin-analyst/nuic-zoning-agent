from __future__ import annotations

import shutil
import pymupdf
import pytest

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import ManagedRegulatorySource, SourceManagerRole
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService


class Response:
    status_code = 200
    encoding = "utf-8"
    def __init__(self, data, content_type): self.content=data; self.headers={"Content-Type": content_type}
    def raise_for_status(self): pass
    def iter_content(self, chunk_size=65536): yield self.content

class Session:
    def __init__(self, response): self.response=response
    def get(self, *_a, **_k): return self.response

@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setattr("src.source_manager.service.validate_remote_url", lambda value: value)
    data=tmp_path/"data"; data.mkdir(); shutil.copy2(DEFAULT_REGISTRY_PATH, data/"zoning_registry.json")
    return SourceManagerService(SourceManagerRepository(data/"zoning_registry.json"))

def draft(service, source_id="url_source"):
    return service.create_draft_source(ManagedRegulatorySource(document_id=source_id, document_title="Remote Source", source_url="https://jerseycitynj.gov/source", uploaded_by="u", uploader_session_id="u"), role=SourceManagerRole.VIEWER)

def pdf_data():
    pdf=pymupdf.open(); pdf.new_page().insert_text((72,72), "Historic local districts and landmarks searchable guidance."); data=pdf.tobytes(); pdf.close(); return data

def test_url_draft_created_before_fetch(service, monkeypatch):
    monkeypatch.setattr(service, "fetch_public_source_url", lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("fetch before commit")))
    assert draft(service)["activation_status"] == "Draft"

def test_direct_pdf_url_detected_by_magic_bytes(service):
    draft(service)
    result=service.fetch_public_source_url("url_source", session=Session(Response(pdf_data(), "text/html")))
    assert result["content_type"] == "PDF"

def test_direct_pdf_url_uses_pdf_parser_and_chunks(service, monkeypatch):
    draft(service)
    monkeypatch.setattr(service, "fetch_public_source_url", lambda *_a, **_k: {"content_hash":"x", "data":pdf_data(), "content_type":"PDF", "final_url":"https://jerseycitynj.gov/source.pdf"})
    result=service.process_source("url_source", user="u", role=SourceManagerRole.VIEWER)
    assert result["detected_remote_content_type"] == "PDF"
    assert result["page_count"] == 1 and result["processing_result"]["chunks_path"]

def test_html_url_uses_html_parser(service, monkeypatch):
    draft(service)
    html=b"<html><title>Guide</title><body><script>bad()</script>Historic district searchable guidance.</body></html>"
    monkeypatch.setattr(service, "fetch_public_source_url", lambda *_a, **_k: {"content_hash":"x", "data":html, "content_type":"HTML", "final_url":"https://jerseycitynj.gov/source"})
    result=service.process_source("url_source", user="u", role=SourceManagerRole.VIEWER)
    assert result["detected_remote_content_type"] == "HTML" and result["processing_result"]["chunks_path"]

def test_url_fetch_failure_preserves_draft(service, monkeypatch):
    record=draft(service); before=service.repository.load()["source_manager"]["production_index"]
    monkeypatch.setattr(service, "fetch_public_source_url", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("network")))
    result=service.process_source("url_source", user="u", role=SourceManagerRole.VIEWER)
    assert result["activation_status"] == "Failed" and service.repository.load()["documents"][record["document_id"]]
    assert service.repository.load()["source_manager"]["production_index"] == before
