from __future__ import annotations

from pathlib import Path


def test_streamlit_uses_unified_property_qa_panel():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")

    assert "Ask About This Property" in source
    assert "answer_unified_property_question" in source
    assert "render_property_qa(result)" in source
    assert "render_document_qa(result)" not in source


def test_streamlit_unified_question_request_does_not_send_document_id():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    panel_source = source[source.index("def render_property_qa") :]

    service_call = panel_source[
        panel_source.index("answer_unified_property_question(") :
        panel_source.index("intent_override=intent_override", panel_source.index("answer_unified_property_question("))
    ]
    assert "document_id" not in service_call
    assert "property_answer" in panel_source
    assert "Supporting Sources" in source
    assert 'st.subheader("Relevant Source Excerpts")' not in panel_source
    assert "render_supporting_sources(answer)" in panel_source
    assert "Important Notes" in panel_source
    assert "st.session_state.pop(\"property_answer\", None)" in source
