from pathlib import Path

from streamlit.testing.v1 import AppTest

import streamlit_app as app


SOURCE = Path("streamlit_app.py").read_text(encoding="utf-8")
START = SOURCE.index("def render_development_scenario_calculator")
END = SOURCE.index("\ndef _render_applicable_document_preview", START)
CALCULATOR_UI = SOURCE[START:END]
EXPECTED_HEADINGS = [
    "##### Verified Parcel Facts",
    "##### Verified Regulatory Standards",
    "##### Eligibility and Constraints",
    "##### Planning assumptions",
    "##### Scenario Results",
    "##### Disclaimer / Review Items",
]


def _app_test(extra=""):
    return AppTest.from_string(
        f"""
import streamlit as st
import streamlit_app as app
from tests.test_phase19_1_regulatory_propagation import _build
address = st.selectbox("Fixture property", ["property-a", "property-b"])
payload = _build(coverage=True, with_assumptions=True).model_dump(mode="json")
payload["property_summary"]["normalized_address"] = address
{extra}
app.render_development_scenario_calculator(payload)
"""
    ).run(timeout=30)


def _headings(test_app):
    values = [item.value for item in test_app.markdown]
    return [value for value in values if value in EXPECTED_HEADINGS]


def test_scenario_submit_does_not_call_st_rerun():
    assert "st.rerun(" not in CALCULATOR_UI
    assert "st.experimental_rerun(" not in CALCULATOR_UI


def test_scenario_result_container_is_always_rendered():
    container_index = CALCULATOR_UI.index("results_container = st.container()")
    missing_input_check = CALCULATOR_UI.index("if not template_payload:")
    assert container_index < missing_input_check
    assert 'results_container.markdown("##### Scenario Results")' in CALCULATOR_UI


def test_scenario_results_use_stable_display_order():
    assert app.SCENARIO_RESULT_DISPLAY_ORDER == (
        "coverage_footprint", "geometry_controlled_footprint", "buildable_footprint",
        "story_gfa", "far_gfa_cap", "gross_floor_area",
        "residential_gross_area", "net_residential_area", "area_units",
        "density_units", "estimated_units", "required_parking",
        "scenario_parking", "required_open_space", "height_check",
    )
    assert "for result_key in SCENARIO_RESULT_DISPLAY_ORDER:" in CALCULATOR_UI


def test_scenario_submit_renders_result_in_same_run():
    test_app = _app_test()
    test_app.button[0].click()
    test_app.run(timeout=30)
    assert not test_app.exception
    assert app.SCENARIO_RESULT_STATE_KEY in test_app.session_state
    assert "##### Scenario Results" in _headings(test_app)


def test_scenario_result_keys_are_unique():
    assert len(app.SCENARIO_RESULT_DISPLAY_ORDER) == len(
        set(app.SCENARIO_RESULT_DISPLAY_ORDER)
    )


def test_scenario_dynamic_region_does_not_use_unsafe_html():
    assert "unsafe_allow_html" not in CALCULATOR_UI
    assert "st.empty(" not in CALCULATOR_UI
    assert ".empty()" not in CALCULATOR_UI
    assert "<script" not in CALCULATOR_UI.casefold()


def test_multiple_scenario_submissions_preserve_component_structure():
    test_app = _app_test()
    baseline_headings = _headings(test_app)
    baseline_result_count = len(test_app.markdown)
    for efficiency, unit_size in ((75, 800), (70, 900), (72, 850), (78, 775), (80, 750)):
        test_app.number_input[1].set_value(float(efficiency))
        test_app.number_input[2].set_value(float(unit_size))
        test_app.button[0].click()
        test_app.run(timeout=30)
        assert not test_app.exception
        assert _headings(test_app) == baseline_headings == EXPECTED_HEADINGS
        assert len(test_app.markdown) == baseline_result_count


def test_scenario_validation_error_does_not_change_top_level_order():
    test_app = _app_test()
    baseline = _headings(test_app)
    test_app.number_input[3].set_value(999999.0)
    test_app.button[0].click()
    test_app.run(timeout=30)
    assert not test_app.exception
    assert _headings(test_app) == baseline == EXPECTED_HEADINGS
    assert test_app.error


def test_property_change_preserves_stable_calculator_structure():
    test_app = _app_test()
    baseline = _headings(test_app)
    test_app.button[0].click()
    test_app.run(timeout=30)
    test_app.selectbox[0].select("property-b")
    test_app.run(timeout=30)
    assert not test_app.exception
    assert _headings(test_app) == baseline == EXPECTED_HEADINGS
    assert test_app.number_input[1].value == 80.0
    test_app.button[0].click()
    test_app.run(timeout=30)
    assert not test_app.exception


def test_recalculate_does_not_trigger_retrieval_or_llm():
    for forbidden in (
        "retrieve_live_zoning_context(",
        "answer_unified_property_question(",
        "resolve_address(",
        "query_arcgis",
        "llm",
    ):
        assert forbidden not in CALCULATOR_UI.casefold()
