from __future__ import annotations

from contextlib import nullcontext

import streamlit_app
from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode


class _StreamlitRecorder:
    def __init__(self):
        self.subheaders: list[str] = []
        self.markdowns: list[str] = []
        self.writes: list[str] = []
        self.expanders: list[str] = []
        self.captions: list[str] = []

    def subheader(self, value):
        self.subheaders.append(value)

    def caption(self, value):
        self.captions.append(value)

    def expander(self, label, **_kwargs):
        self.expanders.append(label)
        return nullcontext()

    def markdown(self, value):
        self.markdowns.append(value)

    def write(self, value):
        self.writes.append(value)


def test_supporting_sources_is_the_only_excerpt_renderer(monkeypatch):
    recorder = _StreamlitRecorder()
    monkeypatch.setattr(streamlit_app, "st", recorder)
    excerpt = {
        "citation_number": 1,
        "document_title": "Plan",
        "page_label": "PDF page 24",
        "excerpt": "Maximum Building Height is 55 feet.",
    }
    answer = {
        "supporting_sources": [
            {
                "citation_number": 1,
                "document_id": "plan",
                "document_title": "Plan",
                "display_locator": "Neighborhood Mixed Use — Bulk Standards, PDF page 24",
                "source_role_label": "Controlling redevelopment-plan rule",
                "page_number": 24,
                "source_anchor": None,
            },
            {
                "citation_number": 2,
                "document_id": "ldo",
                "document_title": "LDO",
                "display_locator": "§345-40 — Site-plan review",
                "source_role_label": "Supplemental procedure",
                "page_number": None,
                "source_anchor": "section-345-40",
            },
        ],
        "relevant_excerpts": [excerpt, dict(excerpt)],
    }

    streamlit_app.render_supporting_sources(answer)

    assert recorder.subheaders == ["Supporting Sources"]
    assert "Relevant Source Excerpts" not in recorder.subheaders
    assert recorder.writes == ["“Maximum Building Height is 55 feet.”"]
    assert recorder.expanders == [
        "[1] Neighborhood Mixed Use — Bulk Standards, PDF page 24",
        "[2] §345-40 — Site-plan review",
    ]
    assert "**PDF page:** 24" in recorder.markdowns
    assert any("§345-40" in value for value in recorder.markdowns)


def test_source_citations_and_backend_evidence_are_unchanged():
    response = answer_property_question(
        address="127-129 Warner Ave, Jersey City, NJ",
        question="What is the maximum building height?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=4,
    )

    assert response.answer_claims
    assert response.relevant_excerpts
    assert [source.citation_number for source in response.supporting_sources] == list(
        range(1, len(response.supporting_sources) + 1)
    )
    assert all(claim.source_indexes and claim.citation_numbers for claim in response.answer_claims)

