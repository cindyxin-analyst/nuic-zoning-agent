from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from src.api import create_app
from src.external_sources.document_loader import (
    DocumentTooLargeError, InvalidDocumentError, SafeExternalHttpClient,
    SourceUnavailableError, UnsafeSourceError, _validate_host,
    load_registered_document,
)
from src.external_sources.models import KnowledgeStorageMode, RegisteredKnowledgeSource
from src.settings import Settings


def remote_source(**updates):
    values = dict(
        source_id="test_source", document_id="test_document", title="Test",
        publisher="City", jurisdiction="Jersey City", source_type="official",
        authority_level="official_administrative_guidance",
        storage_mode=KnowledgeStorageMode.REMOTE_OFFICIAL_URL,
        remote_url_env="TEST_DOCUMENT_URL", allowed_domains=("example.com",),
        maximum_file_size_mb=1,
    )
    values.update(updates)
    return RegisteredKnowledgeSource(**values)


def test_registered_remote_fetch_only():
    assert not hasattr(SafeExternalHttpClient, "fetch_any_url")
    assert hasattr(SafeExternalHttpClient, "fetch_registered_source")


def test_private_ip_rejected():
    resolver = lambda *a, **k: [(None, None, None, None, ("127.0.0.1", 443))]
    with pytest.raises(UnsafeSourceError):
        _validate_host("https://example.com/a.pdf", ("example.com",), resolver)


def test_unapproved_domain_rejected():
    with pytest.raises(UnsafeSourceError):
        _validate_host("https://evil.test/a.pdf", ("example.com",), lambda *a, **k: [])


class Response:
    def __init__(self, *, location=None, content=b"%PDF-1.7"):
        self.is_redirect = location is not None
        self.headers = {"Location": location} if location else {"Content-Type": "application/pdf"}
        self._content = content
    def raise_for_status(self): pass
    def iter_content(self, _size): yield self._content


class Session:
    def __init__(self, responses): self.responses = iter(responses)
    def get(self, *args, **kwargs): return next(self.responses)


def public_resolver(*args, **kwargs):
    return [(None, None, None, None, ("93.184.216.34", 443))]


def test_redirect_domain_revalidated(monkeypatch, tmp_path):
    monkeypatch.setenv("TEST_DOCUMENT_URL", "https://example.com/a.pdf")
    monkeypatch.setattr("src.external_sources.document_loader.socket.getaddrinfo", public_resolver)
    client = SafeExternalHttpClient(
        Settings(allow_remote_document_fetch=True, external_source_max_retries=0),
        session=Session([Response(location="https://evil.test/a.pdf")]),
    )
    with pytest.raises(UnsafeSourceError):
        client.fetch_registered_source(remote_source(), tmp_path / "a.pdf")


def test_max_file_size_enforced(monkeypatch, tmp_path):
    monkeypatch.setenv("TEST_DOCUMENT_URL", "https://example.com/a.pdf")
    monkeypatch.setattr("src.external_sources.document_loader.socket.getaddrinfo", public_resolver)
    source = remote_source(maximum_file_size_mb=1)
    client = SafeExternalHttpClient(
        Settings(allow_remote_document_fetch=True, external_source_max_retries=0),
        session=Session([Response(content=b"%PDF" + b"x" * (1024 * 1024))]),
    )
    with pytest.raises(DocumentTooLargeError):
        client.fetch_registered_source(source, tmp_path / "a.pdf")


def test_invalid_pdf_signature_rejected(monkeypatch, tmp_path):
    monkeypatch.setenv("TEST_DOCUMENT_URL", "https://example.com/a.pdf")
    monkeypatch.setattr("src.external_sources.document_loader.socket.getaddrinfo", public_resolver)
    client = SafeExternalHttpClient(
        Settings(allow_remote_document_fetch=True, external_source_max_retries=0),
        session=Session([Response(content=b"HTML")]),
    )
    with pytest.raises(InvalidDocumentError):
        client.fetch_registered_source(remote_source(), tmp_path / "a.pdf")


def test_api_does_not_return_internal_path_or_pdf_bytes():
    client = TestClient(create_app())
    response = client.get("/health/knowledge")
    text = response.text.casefold()
    assert response.status_code == 200
    assert "internal_path" not in text
    assert "%pdf" not in text


def test_api_does_not_return_pdf_bytes():
    assert "%PDF" not in TestClient(create_app()).get("/health/knowledge").text


def test_health_endpoint_does_not_expose_secrets(monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", "top-secret-value")
    text = TestClient(create_app()).get("/health/knowledge").text
    assert "top-secret-value" not in text
    assert "storage/" not in text


def test_ui_has_no_public_pdf_download_or_upload():
    text = Path("streamlit_app.py").read_text(encoding="utf-8").casefold()
    assert "download_button" not in text
    assert "file_uploader" not in text
    assert "please download the pdf" not in text


def test_ui_does_not_require_pdf_upload():
    assert "file_uploader" not in Path("streamlit_app.py").read_text(encoding="utf-8")


def test_last_valid_artifact_survives_remote_failure(monkeypatch, tmp_path):
    cached = tmp_path / "test_document.pdf"
    cached.write_bytes(b"%PDF-1.7 cached")
    source = remote_source()
    monkeypatch.setattr(
        "src.external_sources.document_loader.get_registered_knowledge_source",
        lambda _document_id: source,
    )
    settings = Settings(
        allow_remote_document_fetch=True,
        external_source_cache_dir=tmp_path,
        external_source_max_retries=0,
    )
    class FailedClient:
        def fetch_registered_source(self, *_args, **_kwargs):
            raise SourceUnavailableError("offline")
    loaded = load_registered_document("test_document", settings=settings, client=FailedClient())
    assert loaded.source_mode == "last_valid_cache"
    assert loaded.content_hash
