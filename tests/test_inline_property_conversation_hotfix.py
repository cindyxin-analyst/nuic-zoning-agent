from decimal import Decimal
from pathlib import Path

import pytest

from src.conversation.service import (
    PropertyConversationService,
    ensure_current_derived_result,
)
from src.conversation.streamlit_adapter import (
    ensure_property_conversation_state,
    handle_property_followup_submission,
    load_canonical_state,
    validate_conversation_state_readiness,
)


def analysis():
    return {
        "analysis_title": "Preliminary Development Analysis",
        "property_summary": {
            "normalized_address": "1 Main St", "block": "1", "lot": "2",
            "lot_area_sqft": 5000, "parcel_verified": True,
        },
        "applicable_zoning": {
            "base_zoning": "R-1", "redevelopment_plan": "None",
            "overlay": ["Affordable Housing Overlay"], "historic_district": "Not detected",
        },
        "development_standards": [
            {"category": "maximum_stories", "value": 3, "unit": "stories", "source_ids": ["ldo"], "conditions": []},
            {"category": "maximum_height", "value": 35, "unit": "ft", "source_ids": ["ldo"], "conditions": []},
            {"category": "parking", "value": ".3 spaces per bedroom", "source_ids": ["ldo"], "conditions": []},
            {"category": "affordable_housing", "value": "Potentially applicable", "source_ids": ["aho"], "conditions": []},
        ],
        "calculations": {
            "maximum_footprint": {"result": 4250, "status": "calculated", "source_ids": ["ldo"]},
            "gross_envelope": {"result": 12750, "status": "calculated", "source_ids": ["ldo"]},
            "estimated_unit_capacity": {"result": 14, "status": "calculated", "source_ids": ["ldo"]},
        },
        "development_options": {
            "conservative": {"status": "by_right", "story_range": [2, 2], "unit_range": [8, 10], "approval_risk": "lower"},
            "maximum_by_right": {"status": "by_right", "story_range": [3, 3], "unit_range": [12, 14], "approval_risk": "moderate"},
            "upside": {"status": "variance_likely", "story_range": [4, 4], "unit_range": [16, 18], "approval_risk": "higher", "exceeds_verified_limits": ["maximum stories"]},
        },
        "planning_assumptions": {
            "assumption_set_id": "base", "parking_spaces_per_unit": ".5",
            "average_unit_size_sqft": "750", "planning_efficiency": ".8",
        },
        "approval_path": {"project_path_type": "Planning Board conditional-use review"},
        "financial_results": {},
        "sources": [
            {"document_id": "ldo", "document": "Chapter 345"},
            {"document_id": "aho", "document": "AHO ordinance"},
        ],
    }


def ready():
    session = {}
    state = ensure_property_conversation_state(analysis(), session)
    return session, state


def source():
    return Path("streamlit_app.py").read_text(encoding="utf-8")


def test_conversation_rendered_after_supporting_sources_and_before_deep_feasibility():
    main = source()[source().index("def main()"):]
    assert main.index("render_property_qa(result)") < main.index("render_property_conversation_section(")
    assert main.index("render_property_conversation_section(") < main.index("render_deep_analysis(")


def test_conversation_rendered_exactly_once():
    main = source()[source().index("def main()"):]
    assert main.count("render_property_conversation_section(") == 1


def test_chat_input_is_inline_not_bottom_level():
    assert "st.chat_input(" not in source()
    assert 'with st.form("property_followup_inline_form"' in source()


def test_latest_answer_immediately_follows_input_and_history_below():
    renderer = source()[source().index("def render_property_conversation_section"):]
    assert renderer.index("st.form(") < renderer.index("latest = history[-2:]")
    assert renderer.index("latest = history[-2:]") < renderer.index('st.expander("Previous questions and answers")')


def test_suggested_question_buttons_present():
    for question in (
        "How can I build more units here?", "Can I use the Affordable Housing Overlay?",
        "Would I have to go to the Planning Board?", "Would a variance be required?",
        "How much parking would be required?", "Which option gives the best value?",
    ):
        assert question in source()


def test_suggested_button_and_enter_use_same_handler():
    renderer = source()[source().index("def render_property_conversation_section"):]
    assert renderer.count("handle_property_followup_submission(prompt") == 1


def test_initial_state_hydrates_context_rules_scenarios_and_results():
    _, state = ready()
    assert state.current_address == "1 Main St"
    assert state.verified_rules["maximum_stories"]["value"] == 3
    assert set(state.current_scenarios) == {"conservative", "maximum_by_right", "upside"}
    assert state.current_approval_paths["project_path_type"].startswith("Planning Board")
    assert state.current_financial_results == {}


def test_baseline_calculation_registry_created():
    _, state = ready()
    assert state.calculation_registry["maximum_stories"]["result"] == 3
    assert state.calculation_registry["maximum_height"]["result"] == 35
    assert state.calculation_registry["estimated_unit_capacity"]["result"] == 14
    assert state.calculation_registry["approval_route"]["result"]


def test_state_readiness_is_not_id_only():
    _, state = ready()
    status = validate_conversation_state_readiness(state)
    assert status["property_context_ready"]
    assert status["regulatory_context_ready"]
    assert status["scenario_context_ready"]
    assert status["calculation_context_ready"] == "fully_ready"


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("How many stories are allowed?", "3 stories"),
        ("How can I build more units here?", "14"),
        ("Can I use the Affordable Housing Overlay?", "Potentially Applicable"),
        ("Would I have to go to the Planning Board?", "Planning Board"),
        ("Would a variance be required?", "upside"),
        ("How much parking would be required?", "×"),
        ("Which option gives the best value?", "maximum_by_right"),
    ],
)
def test_deterministic_followups_answer_current_property(question, expected):
    session, _ = ready()
    _, response = handle_property_followup_submission(question, session)
    assert "1 Main St" in response.answer
    assert expected in response.answer
    assert "I used the saved property context" not in response.answer


def test_affordable_hypothetical_calculates_or_clarifies():
    session, _ = ready()
    _, response = handle_property_followup_submission("What if I include affordable units?", session)
    assert "AHO eligibility" in response.answer
    assert "must be confirmed" in response.answer


def test_parking_result_can_be_derived_on_demand_and_keeps_version():
    _, state = ready()
    result = ensure_current_derived_result(state, "parking")
    assert result["formula"] == "units × spaces per unit"
    assert result["raw_result"] == 5
    assert result["version_id"] == state.current_version_id


def test_general_followup_never_returns_context_only():
    session, _ = ready()
    _, response = handle_property_followup_submission("Tell me something specific about this parcel", session)
    assert "cannot be concluded" in response.answer
    assert "Existing analysis is preserved" in response.answer


def test_latest_answer_and_history_persist_after_rerun():
    session, state = ready()
    handle_property_followup_submission("How many stories are allowed?", session, message_id="m")
    ensure_property_conversation_state(analysis(), session)
    restored = load_canonical_state(session)
    assert restored.conversation_id == state.conversation_id
    assert len(restored.chat_history) == 2


def test_duplicate_submit_not_duplicated_and_processing_cleared():
    session, _ = ready()
    handle_property_followup_submission("How many stories are allowed?", session, message_id="same")
    handle_property_followup_submission("How many stories are allowed?", session, message_id="same")
    assert len(load_canonical_state(session).chat_history) == 2
    assert session["property_followup_processing"] is False


def test_api_and_ui_use_same_conversation_service():
    assert "PropertyConversationService.handle_follow_up" in Path("src/api.py").read_text(encoding="utf-8")
    assert "PropertyConversationService.handle_follow_up" in Path("src/conversation/streamlit_adapter.py").read_text(encoding="utf-8")


def test_retrieval_avoidance_and_public_output():
    service = Path("src/conversation/service.py").read_text(encoding="utf-8")
    block = service[service.index("def ensure_current_derived_result"):service.index("def _public_value")]
    for forbidden in ("resolve_address(", "resolve_parcel(", "ingest", "FEMA", "query_arcgis"):
        assert forbidden not in block
    session, _ = ready()
    _, response = handle_property_followup_submission("How much parking would be required?", session)
    assert ":\\" not in response.answer
    assert "private_url" not in response.answer
    assert "PDF download" not in response.answer
