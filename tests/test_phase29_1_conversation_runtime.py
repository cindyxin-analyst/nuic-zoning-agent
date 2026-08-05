from decimal import Decimal

import pytest

from src.conversation.repository import SessionConversationStateRepository
from src.conversation.service import PropertyConversationService
from src.conversation.streamlit_adapter import (
    CONVERSATION_ID_KEY,
    ERROR_KEY,
    PROCESSING_KEY,
    REPOSITORY_KEY,
    SESSION_ID_KEY,
    ensure_property_conversation_state,
    get_session_repository,
    handle_property_followup_submission,
    load_canonical_state,
)


def analysis():
    return {
        "normalized_address": "1 Main St",
        "property_context": {
            "block": "1", "lot": "2", "lot_area_sqft": 5000,
            "parcel_geometry": {"status": "verified"},
        },
        "base_zoning": "R-1",
        "redevelopment_plan": None,
        "applicable_overlays": ["Affordable Housing Overlay"],
        "applicable_document_ids": ["chapter-345"],
        "verified_rules": {
            "max_height_ft": 65,
            "aho_eligibility": "requires confirmation",
        },
        "development_scenarios": {
            "by_right": {
                "scenario_id": "by_right",
                "residential_gross_area_sqft": 24000,
                "residential_net_area_sqft": 19000,
            },
            "upside": {
                "scenario_id": "upside",
                "residential_gross_area_sqft": 30000,
                "residential_net_area_sqft": 24000,
            },
        },
        "approval_paths": {"by_right": {"project_path_type": "Administrative"}},
        "calculation_registry": {
            "parking": {
                "formula": "units × spaces per unit",
                "inputs": {"units": 20, "rate": ".5"},
                "result": 10,
            }
        },
        "planning_assumptions": {
            "assumption_set_id": "baseline",
            "planning_efficiency": ".8",
            "average_unit_size_sqft": "650",
            "parking_spaces_per_unit": ".5",
        },
    }


def ready_session():
    session = {}
    state = ensure_property_conversation_state(analysis(), session)
    return session, state


def test_initial_analysis_creates_conversation_state():
    session, state = ready_session()
    assert load_canonical_state(session) == state
    assert session[CONVERSATION_ID_KEY] == state.conversation_id
    assert session[SESSION_ID_KEY] == state.session_id


def test_initial_analysis_creates_baseline_once():
    session, first = ready_session()
    second = ensure_property_conversation_state(analysis(), session)
    assert second.conversation_id == first.conversation_id
    assert len(second.scenario_versions) == 1


def test_followup_input_enabled_when_state_ready():
    session, _ = ready_session()
    assert load_canonical_state(session) is not None


def test_followup_input_disabled_without_property():
    assert ensure_property_conversation_state(None, {}) is None


def test_streamlit_submit_calls_conversation_service(monkeypatch):
    session, _ = ready_session()
    calls = []
    original = PropertyConversationService.handle_follow_up

    def spy(state, message, *, message_id=None):
        calls.append((message, message_id))
        return original(state, message, message_id=message_id)

    monkeypatch.setattr(PropertyConversationService, "handle_follow_up", spy)
    handle_property_followup_submission("How can I build more units here?", session, message_id="m1")
    assert calls == [("How can I build more units here?", "m1")]


def test_followup_message_and_assistant_saved_once():
    session, _ = ready_session()
    handle_property_followup_submission("Can I use AHO?", session, message_id="m1")
    handle_property_followup_submission("Can I use AHO?", session, message_id="m1")
    history = load_canonical_state(session).chat_history
    assert [item["role"] for item in history] == ["user", "assistant"]
    assert all(
        {"message_id", "role", "content", "intent_type", "created_at",
         "version_id", "response_status", "warnings"} <= set(item)
        for item in history
    )


def test_processing_flag_cleared_after_success():
    session, _ = ready_session()
    handle_property_followup_submission("Show current assumptions", session)
    assert session[PROCESSING_KEY] is False


def test_processing_flag_cleared_after_failure_and_state_preserved(monkeypatch):
    session, before = ready_session()

    def fail(*args, **kwargs):
        raise RuntimeError("private detail")

    monkeypatch.setattr(PropertyConversationService, "handle_follow_up", fail)
    with pytest.raises(RuntimeError):
        handle_property_followup_submission("question", session)
    assert session[PROCESSING_KEY] is False
    assert session[ERROR_KEY].startswith("An internal error interrupted this answer")
    assert "Reference:" in session[ERROR_KEY]
    assert load_canonical_state(session) == before


def test_repository_survives_streamlit_rerun():
    session, state = ready_session()
    repository = get_session_repository(session)
    session.pop(REPOSITORY_KEY)
    rebuilt_wrapper = get_session_repository(session)
    assert rebuilt_wrapper is not repository
    assert rebuilt_wrapper.get(state.conversation_id, session_id=state.session_id) == state


def test_repository_not_reinitialized_each_rerun():
    session, _ = ready_session()
    assert get_session_repository(session) is get_session_repository(session)


def test_conversation_and_session_ids_survive_rerun():
    session, state = ready_session()
    ensure_property_conversation_state(analysis(), session)
    assert session[CONVERSATION_ID_KEY] == state.conversation_id
    assert session[SESSION_ID_KEY] == state.session_id


@pytest.mark.parametrize(
    ("question", "fragment"),
    [
        ("How can I build more units here?", "1 Main St"),
        ("Can I use the Affordable Housing Overlay?", "chapter-345"),
        ("Would I have to go to the Planning Board?", "Administrative"),
        ("Would a variance be required?", "cannot be inferred"),
        ("How much parking would be required?", "units × spaces per unit"),
        ("Which option gives the best value?", "by_right"),
    ],
)
def test_general_property_questions_use_current_property(question, fragment):
    session, _ = ready_session()
    _, response = handle_property_followup_submission(question, session)
    assert response.intent.intent_type == "General Property Follow-up"
    assert fragment in response.answer
    assert response.response_status == "Answered"


def test_assumption_change_uses_phase28_patch_pipeline_once():
    session, state = ready_session()
    updated, response = handle_property_followup_submission(
        "Use 750 sq ft average units.", session, message_id="change-1"
    )
    assert response.response_status == "Recalculated"
    assert updated.current_assumptions.average_unit_size_sqft == Decimal("750")
    assert len(updated.scenario_versions) == len(state.scenario_versions) + 1
    handle_property_followup_submission(
        "Use 750 sq ft average units.", session, message_id="change-1"
    )
    assert len(load_canonical_state(session).scenario_versions) == 2


def test_followup_recalculation_skips_retrieval():
    session, _ = ready_session()
    _, response = handle_property_followup_submission(
        "Use 750 sq ft average units.", session
    )
    assert not response.recalculation_plan.retrieval_steps_to_run
    assert {
        "address_resolution", "parcel_resolution", "zoning_resolution",
        "pdf_ingestion", "environmental_gis", "planning_discovery",
    } <= set(response.recalculation_plan.retrieval_steps_to_skip)


def test_new_property_creates_new_conversation_without_history():
    session, first = ready_session()
    handle_property_followup_submission("Can I use AHO?", session)
    changed = analysis()
    changed["property_context"] = {"block": "9", "lot": "8"}
    changed["normalized_address"] = "2 Main St"
    second = ensure_property_conversation_state(changed, session)
    assert second.conversation_id != first.conversation_id
    assert second.chat_history == []


def test_session_repository_enforces_ownership():
    backing = {}
    repository = SessionConversationStateRepository(backing)
    session, state = ready_session()
    repository.save(state)
    assert repository.get(state.conversation_id, session_id="another-session") is None


def test_api_and_streamlit_reference_shared_service():
    api_source = open("src/api.py", encoding="utf-8").read()
    streamlit_source = open("src/conversation/streamlit_adapter.py", encoding="utf-8").read()
    assert "PropertyConversationService.handle_follow_up" in api_source
    assert "PropertyConversationService.handle_follow_up" in streamlit_source


def test_chat_history_rendered_after_rerun_and_visible_error_contract():
    source = open("streamlit_app.py", encoding="utf-8").read()
    assert "history = state.chat_history if state else []" in source
    assert 'with st.chat_message(item.get("role", "assistant"))' in source
    assert source.index('st.form("property_followup_inline_form"') < source.index("latest = history[-2:]")
    assert "st.error(st.session_state[ERROR_KEY])" in source
    assert "Previous questions and answers" in source


def test_followup_response_hides_internal_paths_private_urls_and_downloads():
    payload = analysis()
    payload["approval_paths"]["internal_path"] = r"C:\private\rule.pdf"
    payload["approval_paths"]["private_url"] = "https://private.example/rule.pdf"
    session = {}
    ensure_property_conversation_state(payload, session)
    _, response = handle_property_followup_submission(
        "Would I have to go to the Planning Board?", session
    )
    answer = response.answer.casefold()
    assert "c:\\private" not in answer
    assert "private.example" not in answer
    assert "download" not in answer
