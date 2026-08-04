from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from src.conversation.followup_alignment import (
    ensure_current_development_analysis,
    format_numeric_range,
    normalize_numeric_range,
    validate_followup_analysis_consistency,
)
from src.conversation.streamlit_adapter import (
    ensure_property_conversation_state,
    handle_property_followup_submission,
)
from tests.test_inline_property_conversation_hotfix import analysis


def _ready(payload=None):
    session = {}
    state = ensure_property_conversation_state(payload or analysis(), session)
    return session, state


def _answer(question, payload=None):
    session, _ = _ready(payload)
    _, response = handle_property_followup_submission(question, session)
    return response.answer


def test_second_heading_renamed_only():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    assert source.count('st.header("Inquire About This Property")') == 1


def test_first_ask_heading_unchanged():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    assert source.count('st.header("Ask About This Property")') == 1


def test_baseline_development_analysis_saved():
    _, state = _ready()
    assert state.baseline_development_analysis["analysis_title"] == "Preliminary Development Analysis"


def test_current_development_analysis_saved():
    _, state = _ready()
    assert state.current_development_analysis["development_options"]["maximum_by_right"]["unit_range"] == [12, 14]


def test_followup_reads_current_analysis():
    source = Path("src/conversation/service.py").read_text(encoding="utf-8")
    assert "ensure_current_development_analysis(state)" in source


def test_followup_does_not_reparse_markdown():
    source = Path("src/conversation/followup_alignment.py").read_text(encoding="utf-8")
    assert "markdown" not in source.casefold()


def test_none_not_rendered():
    for question in (
        "How can I build more units here?",
        "Can I use the Affordable Housing Overlay?",
        "How much parking would be required?",
        "Which option gives the best value?",
    ):
        assert "None" not in _answer(question)


def test_raw_list_not_rendered():
    answer = _answer("How can I build more units here?")
    assert "[12, 14]" not in answer
    assert "[16, 18]" not in answer


def test_property_fact_topics_use_deterministic_handlers():
    session, state = _ready()
    state.zoning_context = {
        "base_zoning": {"zone": "R-1", "name": "Neighborhood Housing"},
        "redevelopment_plan": {"plan": None},
        "overlays": [],
        "historic_district": None,
    }
    state.property_context = {"parcel": {"block": "1", "lot": "2", "lot_area_sqft": 5000}}
    questions = {
        "Does a redevelopment plan apply?": "No redevelopment plan",
        "Which overlays apply?": "No mapped overlay",
        "Is this property in a historic district?": "No historic district",
        "What is the block and lot?": "Block 1, Lot 2",
        "What is the parcel area?": "5,000 square feet",
    }
    from src.conversation.service import PropertyConversationService
    for question, fragment in questions.items():
        _, response = PropertyConversationService.handle_follow_up(state, question)
        assert fragment in response.answer
        assert "cannot be concluded" not in response.answer
        assert "{" not in response.answer


def test_numeric_range_formatted():
    assert format_numeric_range([17, 32], unit="units", basis="the current layout") == (
        "Approximately 17–32 units under the current layout"
    )


def test_scenario_values_not_misread_as_range():
    assert normalize_numeric_range(17, unit="units", basis="scenario one") is None
    assert normalize_numeric_range({"a": 17, "b": 32}, unit="units", basis="two scenarios") is None


def test_followup_address_matches_main_analysis():
    assert "1 Main St" in _answer("How can I build more units here?")


def test_followup_zone_matches_main_analysis():
    session, state = _ready()
    main = state.current_development_analysis
    assert validate_followup_analysis_consistency(main, {
        "property_summary": state.property_context,
        "applicable_zoning": state.zoning_context,
    }) == []


def test_followup_stories_matches_main_analysis():
    answer = _answer("How many stories are allowed?")
    assert "3 stories" in answer


def test_followup_units_matches_main_analysis():
    answer = _answer("How can I build more units here?")
    assert "Approximately 14 units" in answer
    assert "Approximately 12–14 units" in answer


def test_followup_parking_matches_main_analysis():
    answer = _answer("How much parking would be required?")
    assert "10 units" in answer and "5 spaces" in answer


def test_stale_analysis_detected():
    payload = analysis()
    stale = deepcopy(payload)
    stale["property_summary"]["block"] = "wrong"
    assert "block" in validate_followup_analysis_consistency(payload, stale)


def test_build_more_units_returns_current_capacity():
    assert "current planning capacity" in _answer("How can I build more units here?")


def test_build_more_units_returns_options():
    answer = _answer("How can I build more units here?")
    assert "Available options:" in answer
    assert "maximum_by_right" in answer


def test_build_more_units_returns_recommendation():
    assert "Recommended next step:" in _answer("How can I build more units here?")


def test_aho_answer_uses_main_analysis():
    answer = _answer("Can I use the Affordable Housing Overlay?")
    assert "Potentially Applicable" in answer
    assert "does not automatically increase the verified physical envelope" in answer


def test_parking_answer_uses_main_analysis():
    answer = _answer("How much parking would be required?")
    assert "units × spaces per unit" in answer


def test_best_value_uses_current_options():
    answer = _answer("Which option gives the best value?")
    assert "maximum_by_right" in answer
    assert "Best preliminary planning value" in answer


def test_missing_financial_inputs_still_allows_planning_recommendation():
    answer = _answer("Which option gives the best value?")
    assert "best financial value cannot be stated" in answer
    assert "Residential rents" in answer


def test_local_rebuild_when_current_analysis_missing():
    _, state = _ready()
    state.current_development_analysis = {}
    rebuilt = ensure_current_development_analysis(state)
    assert rebuilt["property_summary"]["normalized_address"] == "1 Main St"
    assert rebuilt["development_options"]


def test_local_rebuild_does_not_resolve_address():
    source = Path("src/conversation/followup_alignment.py").read_text(encoding="utf-8")
    assert "resolve_address(" not in source


def test_local_rebuild_does_not_reingest_pdf():
    source = Path("src/conversation/followup_alignment.py").read_text(encoding="utf-8")
    assert "ingest_pdf(" not in source.casefold()
    assert "load_document" not in source.casefold()


def test_supporting_sources_preserved():
    _, state = _ready()
    assert state.current_development_analysis["sources"] == analysis()["sources"]
