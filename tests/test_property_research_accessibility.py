from pathlib import Path

from src.ui.property_research_tools import render_property_research_tools
from tests.test_property_research_ui import FakeStreamlit


def test_authority_and_access_labels_are_text_not_color_only():
    fake = FakeStreamlit()
    render_property_research_tools(fake, None)
    output = "\n".join(fake.text)
    assert "Official public source" in output
    assert "Third-party research platform" in output
    assert "Login required" in output
    assert "Account may be required" in output
    assert all(label != "Click here" for label, _ in fake.links)


def test_renderer_has_safe_responsive_links_and_no_sensitive_state():
    source = Path("src/ui/property_research_tools.py").read_text(encoding="utf-8")
    assert "use_container_width=True" in source
    assert "unsafe_allow_html=False" in source
    assert "iframe" not in source.casefold()
    assert "session_state" not in source
    for forbidden in (
        "internal_retrieval_url", "shadow_diff", "raw_score", "internal_score",
        "block=", "lot=", "latitude=", "longitude=",
    ):
        assert forbidden not in source
