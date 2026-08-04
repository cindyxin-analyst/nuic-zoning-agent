from __future__ import annotations

from contextlib import nullcontext
import json
from pathlib import Path
from types import SimpleNamespace

import streamlit_app
from src.schemas.development_analysis import DevelopmentSource
from src.services.full_supporting_sources import (
    FULL_SOURCE_UNAVAILABLE,
    collect_full_applicable_web_source_content,
    reconstruct_source_section,
    sanitize_source_text,
)


R1_SECTION = "CH345ZO_ARTVZODEST_S345-41NEHODI"


def _analysis(*sources):
    return SimpleNamespace(
        sources=list(sources),
        property_summary=SimpleNamespace(
            block="1234", lot="56", lot_area_sqft=5000,
            normalized_address="285 Liberty Ave, Jersey City, NJ",
        ),
    )


def _source(**changes):
    values = dict(
        source_id="chapter-345", document_id="jersey_city_ldo",
        document="Jersey City Land Development Ordinance - Chapter 345",
        section="§ 345-41. - R-1 Neighborhood Housing District.",
        section_id=R1_SECTION, supports=["permitted_uses", "maximum_height"],
    )
    values.update(changes)
    return DevelopmentSource(**values)


def test_non_rdp_full_applicable_section_rendered_without_excerpt_truncation():
    sources = collect_full_applicable_web_source_content(
        _analysis(_source()), ["jersey_city_ldo"]
    )
    assert len(sources) == 1
    source = sources[0]
    assert source.display_mode == "Full Applicable Web Section"
    assert source.verification_status == "AVAILABLE"
    assert len(source.full_applicable_content or "") > 10_000
    assert len(source.full_applicable_content or "") > len(source.excerpt or "")
    assert len(source.chunk_ids) == 4


def test_only_lineage_section_is_included_and_duplicates_are_merged():
    sources = collect_full_applicable_web_source_content(
        _analysis(_source(supports=["permitted_uses"]), _source(supports=["maximum_height"])),
        ["jersey_city_ldo"],
    )
    assert len(sources) == 1
    assert sources[0].section_id == R1_SECTION
    assert sources[0].supports == ["permitted_uses", "maximum_height"]
    assert "§ 345-43" not in (sources[0].full_applicable_content or "")


def test_multi_chunk_order_numbering_conditions_and_exceptions_preserved():
    content, status, metadata = reconstruct_source_section("jersey_city_ldo", R1_SECTION)
    assert status == "AVAILABLE"
    assert metadata["section_number"] == "345-41."
    assert metadata["chunk_ids"] == sorted(metadata["chunk_ids"])
    assert content and "A." in content and "1." in content
    assert "provided" in content.casefold() or "except" in content.casefold()


def test_chunk_overlap_removed_without_reordering(tmp_path):
    rows = [
        {"chunk_id": "doc:sec:001", "section_id": "sec", "text": "A. First rule.\nShared overlap language."},
        {"chunk_id": "doc:sec:002", "section_id": "sec", "text": "Shared overlap language.\nB. Second rule."},
    ]
    (tmp_path / "doc.jsonl").write_text(
        "\n".join(json.dumps(row) for row in rows), encoding="utf-8"
    )
    content, status, _ = reconstruct_source_section("doc", "sec", chunks_root=tmp_path)
    assert status == "AVAILABLE"
    assert content.count("Shared overlap language.") == 1
    assert content.index("A. First") < content.index("B. Second")


def test_reconstruction_failure_has_admin_message_and_no_link(tmp_path):
    content, status, _ = reconstruct_source_section("missing", "section", chunks_root=tmp_path)
    assert content is None and status == "SOURCE_CHUNKS_MISSING"
    assert "administrator re-ingestion" in FULL_SOURCE_UNAVAILABLE
    assert "http" not in FULL_SOURCE_UNAVAILABLE and "Open source" not in FULL_SOURCE_UNAVAILABLE


def test_ldo_missing_lineage_does_not_fall_back_to_short_excerpt():
    source = _source(section_id=None, excerpt="Short snippet with https://example.test")
    restored = collect_full_applicable_web_source_content(_analysis(source))[0]
    assert restored.verification_status == "SOURCE_SECTION_RECONSTRUCTION_FAILED"
    assert restored.full_applicable_content == FULL_SOURCE_UNAVAILABLE
    assert "Short snippet" not in restored.full_applicable_content


def test_parcel_source_shows_used_fields_and_hides_endpoint_and_json():
    parcel = DevelopmentSource(source_id="parcel", document="Jersey City Open Data Parcels")
    source = collect_full_applicable_web_source_content(_analysis(parcel))[0]
    assert source.display_mode == "Parcel Data Summary"
    assert "Block: 1234" in source.full_applicable_content
    assert "Lot: 56" in source.full_applicable_content
    assert "http" not in source.full_applicable_content
    assert "{" not in source.full_applicable_content


class _Recorder:
    def __init__(self):
        self.markdowns = []
        self.writes = []
        self.texts = []
        self.expanders = []

    def markdown(self, value): self.markdowns.append(value)
    def caption(self, value): self.writes.append(value)
    def write(self, value): self.writes.append(value)
    def text(self, value): self.texts.append(value)
    def expander(self, label, **kwargs):
        self.expanders.append((label, kwargs))
        return nullcontext()


def test_non_rdp_supporting_source_title_is_plain_text_and_has_no_external_link(monkeypatch):
    recorder = _Recorder()
    monkeypatch.setattr(streamlit_app, "st", recorder)
    payload = collect_full_applicable_web_source_content(_analysis(_source()))[0].model_dump(mode="json")
    streamlit_app._render_non_rdp_full_supporting_sources([payload])
    assert payload["document"] in recorder.writes
    rendered = " ".join([*recorder.markdowns, *recorder.writes, *recorder.texts])
    assert "http" not in rendered
    assert "Open source" not in rendered
    assert "Download" not in rendered
    assert "[Jersey City" not in rendered


def test_public_supporting_source_serialization_excludes_url_fields():
    source = _source(official_url="https://internal.example/ordinance")
    payload = source.model_dump(mode="json")
    forbidden = {"url", "href", "download_url", "raw_url", "source_link", "official_url"}
    assert forbidden.isdisjoint(payload)


def test_html_is_rendered_as_plain_text_not_unsafe_markdown(monkeypatch):
    recorder = _Recorder()
    monkeypatch.setattr(streamlit_app, "st", recorder)
    payload = _source(
        full_applicable_content=sanitize_source_text(
            "<script>alert(1)</script><style>x{}</style><iframe>bad</iframe><b>Rule text</b>"
        ),
        display_mode="Full Applicable Web Section",
    ).model_dump(mode="json")
    streamlit_app._render_non_rdp_full_supporting_sources([payload])
    assert recorder.texts == ["Rule text"]
    assert all("unsafe_allow_html" not in value for value in recorder.markdowns)


def test_full_content_renderer_is_confined_to_supporting_sources():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    call = '_render_development_supporting_sources(analysis["sources"])'
    assert source.count(call) == 1
    assert source.index(call) > source.index("DEVELOPMENT_ANALYSIS_SECTIONS[5]")


def test_mixed_web_and_standard_sources_use_their_own_renderers(monkeypatch):
    recorder = _Recorder()
    monkeypatch.setattr(streamlit_app, "st", recorder)
    web_source = _source(
        display_mode="Full Applicable Web Section",
        full_applicable_content="Complete applicable web section.",
    ).model_dump(mode="json")
    pdf_source = {
        "document": "Journal Square 2060 Redevelopment Plan",
        "section": "Maximum Building Height",
        "page": 24,
        "excerpt": "Maximum building height is 55 feet.",
        "display_mode": "Standard Source",
    }

    streamlit_app._render_development_supporting_sources([web_source, pdf_source])

    assert [label for label, _ in recorder.expanders] == [web_source["section"]]
    assert any(
        "Journal Square 2060 Redevelopment Plan" in value and "page 24" in value
        for value in recorder.markdowns
    )
    assert "Maximum building height is 55 feet." in recorder.writes
    rendered = " ".join([*recorder.markdowns, *recorder.writes, *recorder.texts])
    assert "http" not in rendered
    assert "Download" not in rendered
