from __future__ import annotations

from pathlib import Path

import pytest

import src.document_search as module
from src.document_search import (
    highlight_search_terms,
    pdf_highlight_rectangles,
    register_document_page_artifact,
    search_within_document,
)


def _register(document_id: str = "hotfix-doc") -> str:
    register_document_page_artifact(
        document_id,
        [
            {"page_number": 1, "text": "Residential use is permitted. Residential parking applies.", "chunk_id": "a"},
            {"page_number": 2, "text": "The building HEIGHT is limited. Zone 1 permits residential uses.", "chunk_id": "b"},
            {"page_number": 5, "text": "Affordable Housing and parking requirements.", "chunk_id": "c"},
        ],
    )
    return document_id


def _ui_source() -> str:
    return Path("streamlit_app.py").read_text(encoding="utf-8")


def test_document_and_query_use_separate_keys():
    source = _ui_source()
    assert 'key="document_search_document_id"' in source
    assert 'key="document_search_query"' in source


def test_search_scoped_to_selected_document():
    first = _register("scope-a")
    register_document_page_artifact("scope-b", [{"page_number": 9, "text": "residential residential"}])
    result = search_within_document(first, "residential")
    assert result.document_id == first
    assert 9 not in result.matched_pages


def test_search_returns_all_matching_pages():
    result = search_within_document(_register(), "residential")
    assert result.matched_pages == [1, 2]


def test_search_counts_page_matches():
    result = search_within_document(_register(), "residential")
    assert result.total_matches == 3
    assert next(hit for hit in result.page_hits if hit.page_number == 1).match_count == 2


def test_search_generates_context_snippet():
    hit = search_within_document(_register(), "height").page_hits[0]
    assert "building HEIGHT is limited" in hit.snippet


def test_search_highlights_case_insensitively():
    assert "<mark>HEIGHT</mark>" in highlight_search_terms("HEIGHT limit", ["height"])


def test_phrase_search():
    result = search_within_document(_register(), '"Affordable Housing"')
    assert result.matched_pages == [5]
    assert result.total_matches == 1


def test_special_characters_escaped():
    rendered = highlight_search_terms("<script>& height", ["<script>", "height"])
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered


def test_empty_query_not_executed():
    result = search_within_document(_register(), " ")
    assert result.search_status == "Invalid Query"
    assert not result.page_hits


def test_no_matches():
    result = search_within_document(_register(), "setback")
    assert result.search_status == "No Matches"


def test_document_not_indexed():
    result = search_within_document("definitely-not-indexed", "height")
    assert result.search_status == "Document Not Indexed"


def test_result_click_updates_preview_page():
    source = _ui_source()
    assert 'st.session_state["document_search_preview_page"] = hit["page_number"]' in source


def test_query_preserved_after_page_change():
    source = _ui_source()
    assert 'key="document_search_query"' in source
    assert 'pop("document_search_query"' not in source


def test_next_previous_match():
    source = _ui_source()
    assert 'button("Previous match"' in source
    assert 'button("Next match"' in source


def test_extracted_text_highlight():
    source = _ui_source()
    assert 'highlight_search_terms(page["text"][:12000], matched_terms)' in source


def test_pdf_coordinate_highlight_when_available(tmp_path):
    fitz = pytest.importorskip("fitz")
    path = tmp_path / "sample.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Residential parking")
    document.save(path)
    document.close()
    rectangles, warning = pdf_highlight_rectangles(path, 1, ["parking"])
    assert rectangles
    assert warning is None


def test_pdf_highlight_failure_preserves_text_results(tmp_path):
    result = search_within_document(_register(), "parking")
    rectangles, warning = pdf_highlight_rectangles(tmp_path / "missing.pdf", 1, ["parking"])
    assert result.page_hits
    assert rectangles == []
    assert warning == "Visual PDF highlight unavailable for this page"


def test_search_does_not_reingest_pdf(monkeypatch):
    monkeypatch.setattr(module, "_load_pages", lambda _document_id: ([{"page_number": 1, "text": "height"}], None))
    assert search_within_document("x", "height").page_hits
    assert "ingest" not in module.search_within_document.__code__.co_names


def test_search_does_not_ocr_again():
    assert "ocr" not in module.search_within_document.__code__.co_names


def test_search_does_not_query_other_documents():
    assert "document_id" in module.search_within_document.__code__.co_varnames
    assert "_load_pages" in module.search_within_document.__code__.co_names


def test_search_result_hides_internal_path():
    result = search_within_document(_register(), "parking").model_dump()
    assert "path" not in str(result).casefold()
