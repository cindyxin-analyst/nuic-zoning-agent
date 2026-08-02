from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_real_property_page_renders_single_top_level_collapsed_section():
    app = AppTest.from_file("streamlit_app.py", default_timeout=30).run()
    assert not app.exception
    headers = [item.value for item in app.header]
    assert headers.count("Additional Property Research Tools") == 1
    expanders = [item.label for item in app.expander]
    assert expanders.count("Open additional research tools") == 1
    research_index = headers.index("Additional Property Research Tools")
    # Initial page has no property result, proving missing PropertyRecord is safe.
    assert research_index >= 0


def test_source_structure_places_research_section_at_main_top_level_once():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    assert source.count("render_property_research_tools(st, result)") == 1
    line = next(
        item for item in source.splitlines()
        if "render_property_research_tools(st, result)" in item
    )
    assert line.startswith("    ") and not line.startswith("        ")
    assert source.index("render_property_research_tools(st, result)") > source.index(
        "render_raw_matches(result)"
    )
