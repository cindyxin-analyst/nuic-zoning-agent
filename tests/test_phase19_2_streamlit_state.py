from contextlib import nullcontext
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import streamlit_app as app
from tests.test_phase19_1_regulatory_propagation import _build


class WidgetOwnedState(dict):
    def __init__(self):
        super().__init__()
        self.instantiated = set()

    def __setitem__(self, key, value):
        if key in self.instantiated:
            raise RuntimeError(f"cannot modify instantiated widget key {key}")
        super().__setitem__(key, value)


class FakeStreamlit:
    def __init__(self):
        self.session_state = WidgetOwnedState()
        self.submit = True
        self.errors = []

    def form(self, *, key, clear_on_submit=False):
        self.session_state.instantiated.add(key)
        return nullcontext()

    def container(self):
        return self

    def number_input(self, *args, key, **kwargs):
        self.session_state.instantiated.add(key)
        return self.session_state.get(key)

    def checkbox(self, *args, key, **kwargs):
        self.session_state.instantiated.add(key)
        return self.session_state.get(key)

    def form_submit_button(self, *args, **kwargs):
        return self.submit

    def error(self, message):
        self.errors.append(message)

    def expander(self, *args, **kwargs):
        return nullcontext()

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


def analysis_payload(address="Stable Phase 19.2 fixture"):
    payload = _build(coverage=True).model_dump(mode="json")
    payload["property_summary"]["normalized_address"] = address
    return payload


def test_scenario_form_key_is_distinct_from_assumptions_state_key():
    assert app.SCENARIO_FORM_KEY != app.SCENARIO_ASSUMPTIONS_STATE_KEY


def test_scenario_widget_keys_are_unique():
    assert len(set(app.SCENARIO_WIDGET_KEYS.values())) == len(app.SCENARIO_WIDGET_KEYS)


def test_scenario_widget_keys_do_not_collide_with_aggregate_keys():
    reserved = {
        app.SCENARIO_FORM_KEY,
        app.SCENARIO_ASSUMPTIONS_STATE_KEY,
        app.SCENARIO_RESULT_STATE_KEY,
        app.SCENARIO_PROPERTY_CONTEXT_KEY,
    }
    assert not reserved & set(app.SCENARIO_WIDGET_KEYS.values())
    assert len(reserved) == 4


def test_assumption_state_is_initialized_before_widgets(monkeypatch):
    fake = FakeStreamlit()
    monkeypatch.setattr(app, "st", fake)
    app.initialize_development_scenario_state(
        defaults=app.default_development_scenario_assumptions(),
        property_context_id="property-a",
    )
    assert app.SCENARIO_ASSUMPTIONS_STATE_KEY in fake.session_state
    assert all(key in fake.session_state for key in app.SCENARIO_WIDGET_KEYS.values())
    assert not fake.session_state.instantiated


def test_submitting_assumptions_does_not_raise_streamlit_api_exception(monkeypatch):
    fake = FakeStreamlit()
    monkeypatch.setattr(app, "st", fake)
    app.render_development_scenario_calculator(analysis_payload())
    assert not fake.errors
    assert app.SCENARIO_RESULT_STATE_KEY in fake.session_state


def test_recalculate_saves_aggregate_assumptions(monkeypatch):
    fake = FakeStreamlit()
    monkeypatch.setattr(app, "st", fake)
    app.render_development_scenario_calculator(analysis_payload())
    saved = fake.session_state[app.SCENARIO_ASSUMPTIONS_STATE_KEY]
    assert saved["planning_efficiency_pct"]["value"] == "80.0"
    assert saved["average_unit_size_sqft"]["value"] == "750.0"


def test_recalculate_saves_scenario_result(monkeypatch):
    fake = FakeStreamlit()
    monkeypatch.setattr(app, "st", fake)
    app.render_development_scenario_calculator(analysis_payload())
    assert fake.session_state[app.SCENARIO_RESULT_STATE_KEY]["calculations"]


def test_recalculate_does_not_assign_to_instantiated_widget_keys(monkeypatch):
    fake = FakeStreamlit()
    monkeypatch.setattr(app, "st", fake)
    app.render_development_scenario_calculator(analysis_payload())
    fake.session_state.instantiated.clear()
    fake.session_state[app.SCENARIO_WIDGET_KEYS["planning_efficiency_pct"]] = 75.0
    fake.session_state[app.SCENARIO_WIDGET_KEYS["average_unit_size_sqft"]] = 800.0
    app.render_development_scenario_calculator(analysis_payload())
    saved = fake.session_state[app.SCENARIO_ASSUMPTIONS_STATE_KEY]
    assert saved["planning_efficiency_pct"]["value"] == "75.0"
    assert saved["average_unit_size_sqft"]["value"] == "800.0"


def test_property_change_clears_all_scenario_widget_keys(monkeypatch):
    fake = FakeStreamlit()
    monkeypatch.setattr(app, "st", fake)
    app.render_development_scenario_calculator(analysis_payload("property-a"))
    old_result = fake.session_state[app.SCENARIO_RESULT_STATE_KEY]
    fake.session_state.instantiated.clear()
    app.initialize_development_scenario_state(
        defaults=app.default_development_scenario_assumptions(),
        property_context_id="property-b",
    )
    assert app.SCENARIO_RESULT_STATE_KEY not in fake.session_state
    assert old_result


def test_property_change_initializes_new_scenario_defaults(monkeypatch):
    fake = FakeStreamlit()
    monkeypatch.setattr(app, "st", fake)
    app.initialize_development_scenario_state(
        defaults=app.default_development_scenario_assumptions(),
        property_context_id="property-a",
    )
    fake.session_state[app.SCENARIO_WIDGET_KEYS["planning_efficiency_pct"]] = 75.0
    app.initialize_development_scenario_state(
        defaults=app.default_development_scenario_assumptions(),
        property_context_id="property-b",
    )
    assert fake.session_state[app.SCENARIO_WIDGET_KEYS["planning_efficiency_pct"]] == 80.0
    assert fake.session_state[app.SCENARIO_PROPERTY_CONTEXT_KEY] == "property-b"


@pytest.mark.parametrize("forbidden", [
    "retrieve_live_zoning_context(",
    "answer_unified_property_question(",
    "resolve_address(",
    "query_arcgis",
])
def test_recalculate_does_not_trigger_retrieval(forbidden):
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    start = source.index("def render_development_scenario_calculator")
    end = source.index("\ndef _render_applicable_document_preview", start)
    assert forbidden not in source[start:end]


def test_recalculate_does_not_trigger_llm():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    start = source.index("def render_development_scenario_calculator")
    end = source.index("\ndef _render_applicable_document_preview", start)
    calculator_ui = source[start:end].casefold()
    assert "llm" not in calculator_ui
    assert "calculate_development_scenario(scenario_inputs)" in calculator_ui


def test_planning_assumption_form_can_be_submitted():
    test_app = AppTest.from_string(
        """
from streamlit_app import render_development_scenario_calculator
from tests.test_phase19_1_regulatory_propagation import _build
render_development_scenario_calculator(
    _build(coverage=True).model_dump(mode="json")
)
"""
    ).run(timeout=30)
    assert not test_app.exception
    test_app.number_input[1].set_value(75.0)
    test_app.number_input[2].set_value(800.0)
    test_app.button[0].click()
    test_app.run(timeout=30)
    assert not test_app.exception
    assert test_app.number_input[1].value == 75.0
    assert test_app.number_input[2].value == 800.0
    saved = test_app.session_state[app.SCENARIO_ASSUMPTIONS_STATE_KEY]
    assert saved["planning_efficiency_pct"]["value"] == "75.0"
    assert saved["average_unit_size_sqft"]["value"] == "800.0"
    assert test_app.session_state[app.SCENARIO_RESULT_STATE_KEY]["calculations"]
    test_app.button[0].click()
    test_app.run(timeout=30)
    assert not test_app.exception
