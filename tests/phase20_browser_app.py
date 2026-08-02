import streamlit as st

from streamlit_app import _clear_property_specific_state, render_development_analysis
from tests.test_development_options_fixtures import _options_for
from tests.test_phase19_1_regulatory_propagation import _build


choice = st.selectbox(
    "Property fixture",
    ("Jackson Hill", "Journal Square", "R-1"),
    key="phase20_browser_property",
)
if st.session_state.get("phase20_browser_property_context") != choice:
    _clear_property_specific_state()
    st.session_state["phase20_browser_property_context"] = choice
if choice == "Jackson Hill":
    analysis = _build()
elif choice == "Journal Square":
    analysis, _ = _options_for("2859 Kennedy Blvd, Jersey City, NJ")
else:
    analysis, _ = _options_for("285 Liberty Ave, Jersey City, NJ")
render_development_analysis(analysis.model_dump(mode="json"))
