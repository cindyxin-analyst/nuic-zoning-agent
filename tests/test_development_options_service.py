from pathlib import Path

from streamlit.testing.v1 import AppTest

import streamlit_app as app
from src.services.development_options_service import (
    build_development_options,
    build_development_options_from_analysis,
)
from tests.test_phase19_1_regulatory_propagation import _build


SERVICE_SOURCE = Path(
    "src/services/development_options_service.py"
).read_text(encoding="utf-8")
UI_SOURCE = Path("streamlit_app.py").read_text(encoding="utf-8")


def built():
    analysis = _build()
    return analysis, build_development_options_from_analysis(
        analysis.model_dump(mode="json")
    )


def test_options_use_phase19_calculator():
    assert "calculate_option_scenario(" in SERVICE_SOURCE
    assert "estimated_units =" not in SERVICE_SOURCE


def test_option_unit_range_uses_two_calculator_runs():
    assert SERVICE_SOURCE.count("calculate_option_scenario(") >= 3
    _, value = built()
    assert value.conservative.lower_result is not None
    assert value.conservative.upper_result is not None


def test_options_do_not_call_llm():
    assert "llm" not in SERVICE_SOURCE.casefold()


def test_options_do_not_repeat_retrieval():
    for forbidden in ("retrieve", "pdf", "arcgis", "resolve_address"):
        assert forbidden not in SERVICE_SOURCE.casefold()
    _, value = built()
    assert value.generated_without_retrieval


def test_results_are_json_serializable():
    _, value = built()
    payload = value.model_dump_json()
    assert '"conservative"' in payload


def test_exactly_one_option_is_recommended():
    _, value = built()
    assert sum(item.recommended for item in (
        value.conservative, value.maximum_by_right, value.upside
    )) == 1


def test_sources_stay_in_applicable_documents():
    analysis, value = built()
    allowed = {
        source.document_id for source in analysis.sources if source.document_id
    }
    assert {ref.document_id for ref in value.source_refs} <= allowed


def test_what_can_i_build_includes_three_options():
    test_app = AppTest.from_string(
        """
import streamlit_app as app
from tests.test_phase19_1_regulatory_propagation import _build
app.render_development_analysis(_build().model_dump(mode="json"))
"""
    ).run(timeout=30)
    assert not test_app.exception
    assert len(test_app.tabs) == 3
    visible = " ".join(item.value for item in test_app.markdown)
    assert "Scenario 1" in visible
    assert "Scenario 2" in visible
    assert "Scenario 3" in visible


def test_standalone_planning_assumptions_ui_remains_removed():
    render = UI_SOURCE[
        UI_SOURCE.index("def render_development_analysis"):
        UI_SOURCE.index("\ndef _scenario_assumption")
    ]
    assert "Planning assumptions" not in render
    assert "Recalculate scenario" not in render


def test_options_show_assumptions_in_option_context():
    assert 'st.expander("Assumptions used"' in UI_SOURCE
    assert "Every value above is a planning assumption" in UI_SOURCE


def test_preliminary_envelope_uses_selected_option():
    test_app = AppTest.from_string(
        """
import streamlit_app as app
from tests.test_phase19_1_regulatory_propagation import _build
app.render_development_analysis(_build().model_dump(mode="json"))
"""
    ).run(timeout=30)
    test_app.radio[0].set_value("maximum_by_right")
    test_app.run(timeout=30)
    assert not test_app.exception
    assert (
        test_app.session_state[app.SELECTED_DEVELOPMENT_OPTION_KEY]
        == "maximum_by_right"
    )
    assert test_app.session_state["preliminary_option_summary"]["option_id"] == "maximum_by_right"


def test_option_switch_does_not_trigger_retrieval():
    renderer = UI_SOURCE[
        UI_SOURCE.index("def render_development_options"):
        UI_SOURCE.index("\ndef render_preliminary_envelope_summary")
    ]
    for forbidden in ("retrieve_live", "answer_unified", "resolve_address", "llm"):
        assert forbidden not in renderer.casefold()


def test_address_change_clears_option_state(monkeypatch):
    state = {
        app.DEVELOPMENT_OPTIONS_STATE_KEY: {"old": True},
        app.SELECTED_DEVELOPMENT_OPTION_KEY: "upside",
        "option_comparison": {"old": True},
        "preliminary_option_summary": {"old": True},
    }
    monkeypatch.setattr(app.st, "session_state", state)
    app._clear_property_specific_state()
    assert not state


def test_phase18_removed_content_does_not_return():
    renderer = UI_SOURCE[
        UI_SOURCE.index("def render_development_options"):
        UI_SOURCE.index("\ndef render_preliminary_envelope_summary")
    ]
    for removed in ("folium", "deck.gl", "mapbox", "unsafe_allow_html"):
        assert removed not in renderer.casefold()


def test_three_options_share_exact_scenario_inputs():
    analysis = _build()
    value = build_development_options(scenario_inputs=analysis.scenario_inputs)
    assert value.shared_verified_inputs
    assert value.generated_without_llm
