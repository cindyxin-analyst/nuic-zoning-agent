from pathlib import Path

from streamlit_app import (
    development_analysis_sections,
    development_finding_status_label,
    routes_to_development_analysis,
)


def test_phase16_is_integrated_into_property_qa_with_no_standalone_entry():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    panel = source[source.index("def render_property_qa") :]
    assert 'Generate "What Can I Build?" Analysis' not in source
    assert "render_development_analysis_entry" not in source
    assert 'st.header("What Can I Build?")' not in source
    assert "answer_unified_property_question(" in panel
    assert '"development_analysis"' in panel
    assert 'st.subheader("Answer")' in panel
    assert "render_development_analysis(analysis)" in panel
    assert development_analysis_sections() == (
        "1. Applicable Zoning",
        "2. Potentially Permitted Development",
        "3. Key Development Standards",
        "4. Preliminary Envelope",
        "5. Key Risks / Human Review",
        "6. Supporting Sources",
    )
    assert development_finding_status_label("permitted") == "Potentially permitted"
    assert development_finding_status_label("unknown") == "Unknown"
    assert "source['official_url']" not in source
    assert "Open official source" not in source
    assert 'st.warning(analysis["disclaimer"])' in source


def test_broad_build_questions_route_to_phase16_but_specific_questions_do_not():
    for question in (
        "What can I build here?",
        "What could I build on this lot?",
        "Please give me a development potential analysis.",
        "Run a development feasibility review",
    ):
        assert routes_to_development_analysis(question)
    for question in (
        "How many stories are allowed?",
        "What uses are permitted?",
        "Are there parking requirements?",
        "Would a variance be required?",
    ):
        assert not routes_to_development_analysis(question)
