from pathlib import Path

from streamlit.testing.v1 import AppTest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STREAMLIT_APP = PROJECT_ROOT / "streamlit_app.py"


FORBIDDEN = {
    "internal_retrieval_url", "shadow_diff", "raw_score", "internal_score",
    "retrieval_trace", "gate_internal_report", "processing_fingerprint",
}


def test_property_page_initial_dom_has_top_level_sections_and_no_internal_data():
    assert STREAMLIT_APP.is_file()
    assert STREAMLIT_APP.parent == PROJECT_ROOT
    app = AppTest.from_file(str(STREAMLIT_APP), default_timeout=30).run()
    assert not app.exception
    visible = "\n".join(
        [item.value for item in app.title]
        + [item.value for item in app.header]
        + [item.value for item in app.subheader]
        + [item.label for item in app.expander]
    )
    assert "Additional Property Research Tools" in visible
    assert all(name not in visible for name in FORBIDDEN)
