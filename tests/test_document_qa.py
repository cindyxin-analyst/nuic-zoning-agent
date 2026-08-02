from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pymupdf
import pytest

from src.agent.document_qa import (
    DocumentAnswer,
    DocumentCitation,
    DocumentQAError,
    answer_document_question,
    download_pdf_in_memory,
    extract_pdf_pages,
    resolve_applicable_document,
    retrieve_supporting_snippets,
)


class FakeResponse:
    def __init__(
        self,
        *,
        payload: dict[str, Any] | None = None,
        content: bytes = b"",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.payload = payload or {}
        self.content = content
        self.headers = headers or {}
        self.closed = False

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self.payload

    def iter_content(self, chunk_size: int) -> list[bytes]:
        return [self.content]

    def close(self) -> None:
        self.closed = True


class FakeSession:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append((url, kwargs))
        return self.response


def _pdf_bytes() -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Maximum building height is 35 feet. Residential use is permitted.",
    )
    second = document.new_page()
    second.insert_text((72, 72), "Parking requirements are listed in Section 12.")
    content = document.tobytes()
    document.close()
    return content


def test_resolves_registry_download_for_jackson_hill() -> None:
    context = {
        "redevelopment_plan": {
            "plan": "Jackson Hill",
            "link": "https://data.jerseycitynj.gov/explore/dataset/jackson-hill-redevelopment-plan-original-adoption0/information/",
        },
        "base_zoning": {"zone": "Jackson Hill", "link": None},
    }
    result = resolve_applicable_document(context)
    assert result["available"] is True
    assert result["document_id"] == "jackson_hill_rdp"
    assert result["pdf_url"].endswith("jackson_hill_redevelopment_plan_amd_2_20240612_pdf")


def test_resolves_dataset_attachment_for_journal_square() -> None:
    response = FakeResponse(
        payload={
            "attachments": [
                {
                    "title": "Journal Square Plan.pdf",
                    "mimetype": "application/pdf",
                    "url": "https://example.test/journal.pdf",
                }
            ]
        }
    )
    session = FakeSession(response)
    context = {
        "redevelopment_plan": {
            "plan": "Journal Square 2060",
            "link": "https://data.jerseycitynj.gov/explore/dataset/journal-square-2060-redevelopment-plan/information/",
        },
        "base_zoning": {"zone": None, "link": None},
    }
    result = resolve_applicable_document(context, session=session)
    assert result["available"] is True
    assert result["pdf_url"].endswith("/journal_square_2060_rdp_amd17_pdf")
    assert session.calls == []


def test_html_only_base_zone_is_reported_without_fake_pdf() -> None:
    context = {
        "redevelopment_plan": {"plan": None, "link": None},
        "base_zoning": {
            "zone": "R-1",
            "link": "https://library.municode.com/nj/jersey_city/codes/code_of_ordinances",
        },
    }
    result = resolve_applicable_document(context)
    assert result["available"] is False
    assert result["pdf_url"] is None
    assert "HTML" in result["message"]


def test_pdf_is_downloaded_and_extracted_in_memory() -> None:
    content = _pdf_bytes()
    response = FakeResponse(
        content=content,
        headers={"Content-Length": str(len(content)), "Content-Type": "application/pdf"},
    )
    session = FakeSession(response)
    downloaded = download_pdf_in_memory("https://example.test/plan.pdf", session=session)
    pages = extract_pdf_pages(downloaded)
    assert downloaded.startswith(b"%PDF")
    assert len(pages) == 2
    assert "35 feet" in pages[0]["text"]
    assert response.closed is True


def test_extracted_document_retains_readable_page_preview_text() -> None:
    pages = extract_pdf_pages(_pdf_bytes())
    assert [page["page_number"] for page in pages] == [1, 2]
    assert pages[0]["text"].startswith("Maximum building height is 35 feet.")
    assert pages[1]["text"] == "Parking requirements are listed in Section 12."


def test_non_pdf_response_is_rejected() -> None:
    session = FakeSession(FakeResponse(content=b"<html>not a pdf</html>"))
    with pytest.raises(DocumentQAError, match="valid PDF"):
        download_pdf_in_memory("https://example.test/not-pdf", session=session)


def test_retrieval_and_extractive_answer_include_pages() -> None:
    pages = extract_pdf_pages(_pdf_bytes())
    snippets = retrieve_supporting_snippets(pages, "What is the maximum building height?")
    assert snippets[0]["page_number"] == 1
    result = answer_document_question(
        {"pages": pages}, "What is the maximum building height?"
    )
    assert result["mode"] == "extractive"
    assert result["citations"][0]["page_number"] == 1
    assert "35 feet" in result["citations"][0]["supporting_text"]


def test_model_answer_requires_grounded_exact_citation() -> None:
    pages = extract_pdf_pages(_pdf_bytes())
    parsed = DocumentAnswer(
        answer="The maximum building height is 35 feet.",
        citations=[
            DocumentCitation(
                page_number=1,
                supporting_text="Maximum building height is 35 feet.",
            )
        ],
        insufficient_evidence=False,
    )
    client = SimpleNamespace(
        responses=SimpleNamespace(
            parse=lambda **kwargs: SimpleNamespace(output_parsed=parsed)
        )
    )
    result = answer_document_question(
        {"pages": pages},
        "What is the maximum building height?",
        client=client,
    )
    assert result["mode"] == "grounded_llm"
    assert result["answer"].endswith("35 feet.")
