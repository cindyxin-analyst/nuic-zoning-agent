from __future__ import annotations

from pathlib import Path

from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode


SOURCE = Path("streamlit_app.py").read_text(encoding="utf-8")


def test_map_legend_is_not_rendered():
    assert "Map Legend" not in SOURCE
    assert "Address Marker: Available" not in SOURCE


def test_demo_capability_sections_are_not_rendered():
    assert "Current demo capability" not in SOURCE
    assert "Next capability" not in SOURCE


def test_phase18_layer_status_text_is_not_rendered():
    for text in (
        "Temporarily unavailable", "Not implemented",
        "Parcel Boundary:", "Base Zoning: Not implemented",
    ):
        assert text not in SOURCE


def test_streamlit_app_does_not_import_map_productization():
    assert "map_productization" not in SOURCE
    assert not Path("src/map_productization.py").exists()


def test_address_search_and_original_map_still_exist():
    assert 'st.text_input("Property Address"' in SOURCE
    assert "retrieve_live_zoning_context(address)" in SOURCE
    assert "st.map(" in SOURCE
    assert 'st.spinner("Matching the address and checking Jersey City GIS layers...")' in SOURCE


def test_property_question_still_uses_evidence_guardrails():
    response = answer_property_question(
        address="2859 Kennedy Blvd, Jersey City, NJ",
        question="What is the maximum height?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
    )
    assert response.audit_metadata.claim_diagnostics["evidence_validation_result"] == "valid"
    assert {item.document_id for item in response.supporting_sources} <= set(
        response.audit_metadata.applicable_document_ids
    )


def test_what_can_i_build_still_uses_evidence_guardrails():
    response = answer_property_question(
        address="127-129 Warner Ave, Jersey City, NJ",
        question="What can I build here?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
    )
    assert response.audit_metadata.claim_diagnostics["evidence_validation_result"] == "valid"
    assert "journal_square_2060_rdp" not in response.evidence_document_ids


def test_address_change_still_clears_previous_property_results():
    for key in (
        "document_answer", "property_answer", "development_analysis",
        "relevant_excerpts", "in_memory_document_content",
        "in_memory_document_chunks", "document_preview_context_key",
    ):
        assert f'st.session_state.pop("{key}", None)' in SOURCE
