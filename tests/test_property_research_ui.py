from contextlib import contextmanager
from pathlib import Path

from src.ui.property_research_tools import (
    DISCLAIMER, EXPANDER_LABEL, LOGIN_NOTICE, TITLE,
    render_property_research_tools,
)


class FakeStreamlit:
    def __init__(self, *, links=True):
        self.text = []
        self.links = []
        if not links:
            self.link_button = None

    @contextmanager
    def expander(self, label, expanded=False):
        self.text.append(label)
        yield

    def caption(self, value):
        self.text.append(value)

    def header(self, value):
        self.text.append(value)

    def markdown(self, value, **kwargs):
        assert kwargs.get("unsafe_allow_html") is not True
        self.text.append(value)

    def link_button(self, label, url, **kwargs):
        self.links.append((label, url))


def test_ui_displays_all_sources_login_notice_and_clickable_links():
    fake = FakeStreamlit()
    render_property_research_tools(fake, None)
    rendered = "\n".join(fake.text)
    assert TITLE in rendered
    for name in (
        "Hudson County Sheriff Foreclosure Sales",
        "Hudson Official Records Search",
        "Jersey City Tyler Portal",
        "Hudson County Tax Records",
        "Hudson County Multiple Listing System",
        "Zillow",
        "StreetEasy — Jersey City Rentals",
        "Jersey City Code of Ordinances",
    ):
        assert name in rendered
    assert "Login required" in rendered
    assert LOGIN_NOTICE in rendered
    assert DISCLAIMER in rendered
    assert len(fake.links) == 8
    assert all(url.startswith("https://") for _, url in fake.links)


def test_safe_markdown_fallback_has_no_html():
    fake = FakeStreamlit(links=False)
    render_property_research_tools(fake, None)
    assert any("[Open Website ↗](https://" in item for item in fake.text)


def test_section_is_after_main_content_and_separate_from_supporting_sources():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    call = source.index("render_property_research_tools(st, result)")
    assert call > source.index("render_property_qa(result)")
    assert call > source.index("render_deep_analysis(result, analyzed_address)")
    assert call > source.index("render_raw_matches(result)")
    # The call is dedented to main's top level, outside `if result:`.
    call_line = next(
        line for line in source.splitlines()
        if "render_property_research_tools(st, result)" in line
    )
    assert call_line.startswith("    render_property_research_tools")
    assert not call_line.startswith("        ")
    renderer = Path("src/ui/property_research_tools.py").read_text(encoding="utf-8")
    assert "render_supporting_sources" not in renderer
    assert "iframe" not in renderer.casefold()
    forbidden = ("password", "credential", "cookie", "token", "text_input")
    assert not any(f"st.{item}" in renderer for item in forbidden)


def test_research_tools_has_its_own_top_level_heading():
    fake = FakeStreamlit()
    render_property_research_tools(fake, None)
    assert fake.text[0] == TITLE
    assert fake.text[1] == EXPANDER_LABEL
    assert TITLE == "Additional Property Research Tools"
