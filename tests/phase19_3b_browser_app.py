import streamlit as st

from streamlit_app import (
    SCENARIO_WIDGET_KEYS,
    default_development_scenario_assumptions,
    development_scenario_property_context_id,
    initialize_development_scenario_state,
    render_development_scenario_calculator,
    render_preliminary_envelope_summary,
)
from tests.test_phase19_1_regulatory_propagation import _build


address = st.selectbox(
    "Fixture property",
    ["property-a", "property-b"],
    key="phase19_3b_browser_property",
)
payload = _build(coverage=False, with_assumptions=True).model_dump(mode="json")
payload["property_summary"]["normalized_address"] = address
initialize_development_scenario_state(
    defaults=default_development_scenario_assumptions(),
    property_context_id=development_scenario_property_context_id(payload),
)
st.session_state[SCENARIO_WIDGET_KEYS["footprint_basis"]] = (
    "Enter assumed average floor plate"
)
st.session_state[SCENARIO_WIDGET_KEYS["assumed_average_floor_plate_sqft"]] = 8000.0
scenario = render_development_scenario_calculator(payload)
render_preliminary_envelope_summary(
    scenario=scenario,
    legacy_envelope=payload.get("calculations"),
)
