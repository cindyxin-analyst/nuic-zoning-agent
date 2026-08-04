from __future__ import annotations

import ast
from pathlib import Path

from streamlit.testing.v1 import AppTest

import streamlit_app as app
from src.services.development_options_service import build_development_options_from_analysis
from tests.test_phase19_1_regulatory_propagation import _build


APP_SOURCE = Path("streamlit_app.py").read_text(encoding="utf-8")


def renderer_source() -> str:
    tree = ast.parse(APP_SOURCE)
    node = next(item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == "render_development_options")
    return ast.get_source_segment(APP_SOURCE, node) or ""


def options_payload():
    analysis = _build().model_dump(mode="json")
    return build_development_options_from_analysis(analysis).model_dump(mode="json")


def test_manual_scenario_selector_not_rendered():
    source = renderer_source()
    for removed in (
        "Selected development option", "Scenario 1 — Conservative / Lower-risk",
        "Scenario 2 — Maximum By-right", "Scenario 3 — Upside / Requires Review",
        "selected_development_option", "st.radio(",
    ):
        assert removed not in source


def test_three_scenarios_still_generated_and_rendered():
    payload = options_payload()
    assert {"conservative", "maximum_by_right", "upside"} <= set(payload)
    test_app = AppTest.from_string(
        "import streamlit_app as app\n"
        "from tests.test_phase19_1_regulatory_propagation import _build\n"
        "app.render_development_analysis(_build().model_dump(mode='json'))"
    ).run(timeout=30)
    assert not test_app.exception and len(test_app.tabs) == 3
    visible = " ".join(item.value for item in test_app.markdown)
    assert all(label in visible for label in ("Scenario 1", "Scenario 2", "Scenario 3"))


def test_comparison_and_recommendation_still_available():
    payload = options_payload()
    assert payload["comparison"]["recommended_option_id"] in {"conservative", "maximum_by_right", "upside"}
    assert payload["comparison"]["lowest_approval_risk_option_id"]
    assert payload["comparison"]["highest_intensity_option_id"]


def test_financial_and_approval_comparison_inputs_remain_available():
    payload = options_payload()
    for key in ("conservative", "maximum_by_right", "upside"):
        option = payload[key]
        assert "approval_risk" in option
        assert "representative_result" in option


def test_current_scenario_resolved_from_canonical_state():
    payload = options_payload()
    assert app.resolve_current_scenario_id({"current_scenario_id": "upside"}, payload) == "upside"
    assert app.resolve_current_scenario_id(None, payload) == payload["selected_option_id"]


def test_invalid_or_old_widget_state_does_not_override_canonical_state():
    payload = options_payload()
    app.st.session_state["selected_development_option"] = "upside"
    assert app.resolve_current_scenario_id(None, payload) == payload["selected_option_id"]


def test_canonical_resolution_falls_back_safely():
    payload = options_payload()
    payload["selected_option_id"] = "unknown"
    payload["comparison"]["recommended_option_id"] = "unknown"
    assert app.resolve_current_scenario_id(None, payload) == "conservative"


def test_conversation_and_planning_assumption_capabilities_remain():
    for required in (
        "Which option gives the best value?", "PROPERTY_CONVERSATION_STATE_KEY",
        "Planning Assumptions", "planning_assumption_last_diff", "scenario_versions",
    ):
        assert required in APP_SOURCE


def test_no_empty_selector_container_and_component_tree_stable():
    source = renderer_source()
    assert "st.empty(" not in source
    assert "st.container(" not in source
    keys = [keyword.value.value for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Call)
            for keyword in node.keywords if keyword.arg == "key" and isinstance(keyword.value, ast.Constant)]
    assert len(keys) == len(set(keys))
