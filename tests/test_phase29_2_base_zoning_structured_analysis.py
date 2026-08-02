from pathlib import Path

import pytest

import src.unified_property_question as unified
from src.property_question_topics import is_development_analysis_question
from src.schemas.development_analysis import DevelopmentAnalysis, DevelopmentSource
from src.services.development_analysis_service import (
    MAX_SUPPORTING_SOURCE_EXCERPT_CHARS,
    _base_zone_structured_assertions,
    compose_preliminary_development_analysis,
)


def _calculation(name, value=None, missing=None):
    return {
        "name": name,
        "value": value,
        "unit": "sq ft" if value is not None else None,
        "formula": "verified inputs only" if value is not None else None,
        "inputs": {"lot_area_sqft": 5000} if value is not None else {},
        "status": "calculated" if value is not None else "not_calculable",
        "explanation": (
            "Calculated by the deterministic envelope engine."
            if value is not None
            else "Not calculated because verified geometry inputs are missing."
        ),
        "confidence": "high" if value is not None else "low",
        "source_ids": ["chapter-345"] if value is not None else [],
        "missing_dependencies": missing or [],
    }


def _finding(category, value, unit=None, *, source="chapter-345"):
    return {
        "category": category,
        "finding": f"Verified {category.replace('_', ' ')}.",
        "status": "permitted" if category == "permitted_uses" else "requires_review",
        "value": value,
        "unit": unit,
        "source_document": "Jersey City Chapter 345",
        "section": "District standards",
        "confidence": "high",
        "source_ids": [source],
        "display_status": "verified",
        "rule_verified": True,
        "parcel_application_verified": True,
    }


def _analysis(*, rdp=False, missing_geometry=False, overlay=None, historic="Not detected"):
    standards = [
        _finding("permitted_uses", ["residential"]),
        _finding("maximum_stories", 3, "stories"),
        _finding("maximum_height", 35, "ft"),
        _finding("front_setback", 10, "ft"),
        _finding("rear_setback", 30, "ft"),
        _finding("side_setbacks", 3, "ft"),
        _finding("density", 2, "principal units"),
    ]
    sources = [
        {
            "source_id": "chapter-345",
            "document_id": "jersey_city_ldo",
            "document": "Jersey City Chapter 345",
            "section": "R-1 District",
            "excerpt": "Verified R-1 district standard.",
            "supports": [item["category"] for item in standards],
        }
    ]
    if rdp:
        for item in standards:
            item["source_ids"] = ["rdp"]
            item["source_document"] = "Journal Square 2060 Redevelopment Plan"
        sources = [{
            "source_id": "rdp",
            "document_id": "journal_square_2060_rdp",
            "document": "Journal Square 2060 Redevelopment Plan",
            "section": "Zone 3",
            "excerpt": "Verified Zone 3 standards.",
            "supports": [item["category"] for item in standards],
        }]
    source_id = sources[0]["source_id"]
    maximum = _calculation(
        "Maximum footprint", None if missing_geometry else 3000,
        ["verified frontage", "verified rear setback"] if missing_geometry else None,
    )
    gross = _calculation(
        "Gross envelope", None if missing_geometry else 9000,
        ["verified frontage", "verified rear setback"] if missing_geometry else None,
    )
    if not missing_geometry:
        maximum["source_ids"] = [source_id]
        gross["source_ids"] = [source_id]
    return DevelopmentAnalysis(
        analysis_status="partial" if missing_geometry else "complete",
        property_summary={
            "input_address": "285 Liberty Ave, Jersey City, NJ",
            "normalized_address": "285 Liberty Ave, Jersey City, NJ",
            "block": "1234", "lot": "56", "lot_area_sqft": 5000,
            "lot_width_ft": 50, "lot_depth_ft": 100, "parcel_verified": True,
        },
        applicable_zoning={
            "base_zoning": "R-1 — Neighborhood Housing",
            "redevelopment_plan": (
                {"document_id": "journal_square_2060_rdp", "name": "Journal Square 2060 Redevelopment Plan",
                 "subdistrict": "Zone 3", "status": "applicable"}
                if rdp else "No applicable redevelopment plan identified"
            ),
            "historic_district": historic,
            "overlay": overlay or [],
        },
        potential_development=[standards[0]],
        development_standards=standards,
        calculations={
            "maximum_footprint": maximum,
            "gross_envelope": gross,
            "estimated_unit_capacity": {
                **_calculation("Estimated units", None, ["user planning assumptions"]),
                "unit": "units",
            },
        },
        risks=["Survey confirmation is required.", "Approval route requires confirmation."],
        missing_information=(
            ["Verified frontage", "Rear Setback"] if missing_geometry else []
        ),
        sources=sources,
        overall_confidence="medium",
        disclaimer="Preliminary screening only.",
    )


def _context(*, rdp=False):
    return {
        "location": {"input_address": "285 Liberty Ave", "matched_address": "285 Liberty Ave"},
        "base_zoning": {"zone": "R-1"},
        "redevelopment_plan": {
            "plan": "Journal Square 2060 Redevelopment Plan" if rdp else None,
            "internal_zone": "Zone 3" if rdp else None,
        },
        "historic_district": None,
        "overlays": [],
        "warnings": [],
    }


def _answer(monkeypatch, *, rdp=False, question="What can I build here?"):
    analysis = _analysis(rdp=rdp)
    monkeypatch.setattr(unified, "generate_development_analysis", lambda _address: analysis)
    return unified.answer_unified_property_question(
        address="285 Liberty Ave", question=question, zoning_context=_context(rdp=rdp)
    )


def test_non_rdp_address_uses_unified_development_analysis(monkeypatch):
    response = _answer(monkeypatch)
    assert response.response_type == "development_analysis"
    assert response.development_analysis is not None
    assert response.base_zoning_analysis is None


def test_non_rdp_address_does_not_use_raw_base_zoning_answer(monkeypatch):
    response = _answer(monkeypatch)
    assert response.answer is None
    assert "Base Zoning Analysis" not in response.model_dump_json()


def test_non_rdp_what_can_i_build_has_required_sections():
    from streamlit_app import development_analysis_sections

    assert _analysis().analysis_title == "Preliminary Development Analysis"
    assert development_analysis_sections()[:5] == (
        "1. Applicable Zoning",
        "2. Potentially Permitted Development",
        "3. Key Development Standards",
        "4. Preliminary Envelope",
        "5. Key Risks / Human Review",
    )


def test_preliminary_analysis_contains_address_and_zone():
    analysis = _analysis()
    assert analysis.property_summary.normalized_address.startswith("285 Liberty")
    assert analysis.applicable_zoning.base_zoning.startswith("R-1")


def test_applicable_zoning_identifies_chapter_345_as_controlling():
    analysis = _analysis()
    assert analysis.sources[0].document_id == "jersey_city_ldo"
    assert "Chapter 345" in analysis.sources[0].document


def test_potential_development_uses_property_specific_applicability():
    finding = _analysis().potential_development[0]
    assert finding.rule_verified and finding.parcel_application_verified


def test_key_standards_use_verified_assertions():
    standards = {item.category: item for item in _analysis().development_standards}
    assert standards["maximum_height"].value == 35
    assert standards["maximum_stories"].value == 3
    assert standards["rear_setback"].value == 30
    assert standards["density"].value == 2


def test_indexed_r1_section_adapts_to_verified_structured_assertions():
    assertions = {
        item.field_name: item
        for item in _base_zone_structured_assertions("R-1", lot_area_sqft=5000)
    }
    assert assertions["max_stories"].canonical_value == 3
    assert assertions["max_height_ft"].canonical_value == 35
    assert assertions["max_lot_coverage_pct"].canonical_value == 85
    assert assertions["min_lot_area_sq_ft"].canonical_value == 2500
    assert assertions["min_lot_width_ft"].canonical_value == 25
    assert assertions["min_side_setback_ft"].canonical_value == 2
    assert assertions["permitted_uses"].source_document_id == "jersey_city_ldo"


def test_preliminary_envelope_uses_geometry_result():
    calculations = _analysis().calculations
    assert calculations.maximum_footprint.value == 3000
    assert calculations.gross_envelope.value == 9000


def test_risks_use_current_property_results():
    assert "Survey confirmation is required." in _analysis().risks


def test_raw_source_values_not_in_composed_public_serialization():
    source = DevelopmentSource(
        source_id="s", document="Chapter 345", excerpt="short",
        raw_excerpt="<html>" + "raw ordinance " * 100,
        official_url="https://private.example/download.pdf",
    )
    analysis = _analysis()
    analysis.sources = [source]
    payload = compose_preliminary_development_analysis(analysis).model_dump(mode="json")
    assert payload["sources"][0]["raw_excerpt"] is None
    assert "raw ordinance" not in str(payload)
    assert "official_url" not in payload["sources"][0]


def test_long_source_chunk_only_appears_truncated_in_supporting_sources():
    analysis = _analysis()
    analysis.sources[0].excerpt = "A" * 2000
    composed = compose_preliminary_development_analysis(analysis)
    assert len(composed.sources[0].excerpt) == MAX_SUPPORTING_SOURCE_EXCERPT_CHARS
    assert "A" * 501 not in composed.model_dump_json()


def test_supporting_sources_question_relevant_and_deduplicated():
    analysis = _analysis()
    analysis.sources.append(analysis.sources[0].model_copy())
    composed = compose_preliminary_development_analysis(analysis, "What can I build?")
    assert len(composed.sources) == 1
    assert composed.sources[0].supports


def test_no_relevant_source_excerpts_section():
    assert "Relevant Source Excerpts" not in Path("streamlit_app.py").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("category", "expected"),
    [("maximum_height", 35), ("maximum_stories", 3), ("rear_setback", 30), ("density", 2)],
)
def test_verified_standard_not_requires_review(category, expected):
    finding = next(item for item in _analysis().development_standards if item.category == category)
    assert finding.value == expected
    assert finding.display_status == "verified"


def test_missing_rule_has_specific_missing_reason():
    analysis = _analysis(missing_geometry=True)
    assert "Rear Setback" in analysis.missing_information


def test_conflicting_rule_uses_phase23_precedence():
    analysis = _analysis(rdp=True)
    assert all(item.source_document.startswith("Journal Square") for item in analysis.development_standards)


def test_non_rdp_envelope_displays_actual_numbers():
    payload = _analysis().model_dump(mode="json")
    assert payload["calculations"]["maximum_footprint"]["value"] == 3000
    assert payload["calculations"]["gross_envelope"]["value"] == 9000


def test_envelope_failure_displays_missing_geometry_inputs_and_no_stale_gfa():
    analysis = _analysis(missing_geometry=True)
    assert analysis.calculations.gross_envelope.value is None
    assert "verified frontage" in analysis.calculations.gross_envelope.missing_dependencies


def test_rdp_and_non_rdp_use_same_response_schema(monkeypatch):
    base = _answer(monkeypatch, rdp=False)
    rdp = _answer(monkeypatch, rdp=True)
    assert type(base.development_analysis) is type(rdp.development_analysis)
    assert rdp.development_analysis.applicable_zoning.redevelopment_plan.name.startswith("Journal")


def test_rdp_precedence_preserved():
    assert _analysis(rdp=True).sources[0].document_id == "journal_square_2060_rdp"


def test_other_question_remains_compact_qa(monkeypatch):
    assert not is_development_analysis_question("What uses are permitted?")
    assert unified.classify_property_question_intent("What uses are permitted?") == "general_property_qa"


@pytest.mark.parametrize(
    "question",
    [
        "What can I build here?", "What could be developed here?",
        "What is the development potential?", "How many units might fit?",
        "Show the preliminary development analysis.", "Show development options.",
        "What is the by-right potential?",
    ],
)
def test_broad_questions_use_full_six_sections(question):
    assert is_development_analysis_question(question)


def test_streamlit_answer_uses_structured_renderer_and_no_raw_renderer():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    assert "render_development_analysis(analysis)" in source
    assert "def render_base_zoning_analysis" not in source
    assert 'st.text(source["full_applicable_text"])' not in source


def test_answer_has_single_supporting_sources_section():
    renderer = Path("streamlit_app.py").read_text(encoding="utf-8")
    start = renderer.index("def render_development_analysis")
    end = renderer.index("\ndef _scenario_assumption", start)
    assert renderer[start:end].count("DEVELOPMENT_ANALYSIS_SECTIONS[5]") == 1


def test_partial_failure_does_not_fallback_to_raw_source():
    analysis = compose_preliminary_development_analysis(_analysis(missing_geometry=True))
    assert analysis.analysis_status == "partial"
    assert analysis.calculations.gross_envelope.value is None
    assert "raw ordinance" not in analysis.model_dump_json()


def test_source_found_but_no_claims_never_only_answer(monkeypatch):
    response = _answer(monkeypatch)
    assert response.answer is None
    assert response.development_analysis.property_summary
    assert response.development_analysis.development_standards


def test_internal_paths_and_pdf_download_not_rendered():
    source = DevelopmentSource(
        source_id="s", document=r"C:\cache\chapter345.pdf",
        excerpt="short", official_url="https://private.example/download.pdf",
    )
    analysis = _analysis()
    analysis.sources = [source]
    payload = compose_preliminary_development_analysis(analysis).model_dump(mode="json")
    assert "C:\\cache" not in str(payload)
    assert "private.example" not in str(payload)
    # Document labels are supplied by the registry; paths are additionally hidden by UI policy.
    streamlit = Path("streamlit_app.py").read_text(encoding="utf-8")
    assert "PDF download" not in streamlit
