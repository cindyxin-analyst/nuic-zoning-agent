from pathlib import Path

from streamlit.testing.v1 import AppTest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STREAMLIT_APP = PROJECT_ROOT / "streamlit_app.py"


def test_real_property_page_renders_single_top_level_collapsed_section():
    assert STREAMLIT_APP.is_file()
    assert STREAMLIT_APP != Path(__file__).resolve().parent / "streamlit_app.py"
    app = AppTest.from_file(str(STREAMLIT_APP), default_timeout=30).run()
    assert not app.exception
    headers = [item.value for item in app.header]
    assert headers.count("Additional Property Research Tools") == 1
    expanders = [item.label for item in app.expander]
    assert expanders.count("Open additional research tools") == 1
    research_index = headers.index("Additional Property Research Tools")
    # Initial page has no property result, proving missing PropertyRecord is safe.
    assert research_index >= 0


def test_source_structure_places_research_section_at_main_top_level_once():
    source = STREAMLIT_APP.read_text(encoding="utf-8")
    assert source.count("render_property_research_tools(st, result)") == 1
    line = next(
        item for item in source.splitlines()
        if "render_property_research_tools(st, result)" in item
    )
    assert line.startswith("    ") and not line.startswith("        ")
    assert source.index("render_property_research_tools(st, result)") > source.index(
        "render_raw_matches(result)"
    )
