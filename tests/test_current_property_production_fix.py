from __future__ import annotations

import ast
from pathlib import Path

import pytest

from src.current_property_state import (
    build_current_property_state,
    build_property_question_context,
    ensure_rules_ready,
    load_current_property_state,
    store_current_property_state,
)
from src.conversation.streamlit_adapter import handle_property_followup_submission
from src.runtime_context import get_runtime_context
from src.schemas.property import ZoningRecord
from src.schemas.development_analysis import DevelopmentFinding
from src.services.development_analysis_service import _public_confidence_assessment
from src.property_question_topics import is_development_analysis_question
from src.conversation.service import handle_base_zoning_question


ROOT = Path(__file__).resolve().parents[1]


def _r1_state():
    return build_current_property_state("1 Test St", {
        "location": {"input_address": "1 Test St", "matched_address": "1 Test St"},
        "parcel": {"lot_area_sqft": 2500},
        "base_zoning": {"zone": "R-1", "name": "Neighborhood Housing"},
        "redevelopment_plan": {"plan": None},
        "overlays": [], "historic_district": None,
    })


def test_only_one_current_property_state_class_definition_exists():
    definitions = []
    for path in (ROOT / "src").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(isinstance(node, ast.ClassDef) and node.name == "CurrentPropertyState" for node in ast.walk(tree)):
            definitions.append(path.relative_to(ROOT).as_posix())
    assert definitions == ["src/schemas/current_property.py"]


def test_r1_lookup_ask_context_and_document_resolution_share_state():
    session = {}
    store_current_property_state(session, _r1_state())
    advanced = ensure_rules_ready(session, question="How many stories are allowed?")
    assert advanced.lookup_ready is True
    assert advanced.base_zoning["zone"] == "R-1"
    assert "jersey_city_ldo" in {item["document_id"] for item in advanced.applicable_documents}
    assert build_property_question_context(advanced)["base_zoning"]["zone"] == "R-1"
    assert advanced.rules_ready is True


def test_question_context_detects_base_zone_synchronization_error():
    state = _r1_state()
    state.raw_zoning_context["base_zoning"] = {"zone": "R-3"}
    # The adapter always projects the canonical visible value, preventing a
    # stale raw payload from producing the false no-zoning conclusion.
    assert build_property_question_context(state)["base_zoning"]["zone"] == "R-1"


def test_lookup_level_inquire_works_and_feasibility_question_degrades():
    session = {}
    store_current_property_state(session, _r1_state())
    _, lookup_response = handle_property_followup_submission(
        "What is the current zoning?", session, message_id="lookup"
    )
    assert "R-1" in lookup_response.answer
    _, partial = handle_property_followup_submission(
        "How can I build more units here?", session, message_id="partial"
    )
    assert partial.response_status == "Partially Answered"
    assert "Pending inputs:" in partial.answer
    assert load_current_property_state(session).base_zoning["zone"] == "R-1"


def test_application_runtime_exposes_one_existing_active_index():
    runtime = get_runtime_context()
    assert runtime.hydrated and runtime.manifest_valid
    assert runtime.active_index_path
    assert Path(runtime.active_index_path).is_file()


@pytest.mark.parametrize("question", [
    "What can I build here?", "What can be built here?",
    "What is the development potential?", "Show the buildable envelope.",
    "What development is permitted here?",
])
def test_all_buildable_questions_route_before_general_qa(question):
    assert is_development_analysis_question(question)


def test_inquire_base_zoning_uses_public_presenter_without_raw_payload():
    from src.conversation.streamlit_adapter import ensure_property_conversation_state, load_canonical_state
    session = {}
    state = _r1_state()
    store_current_property_state(session, state)
    ensure_property_conversation_state({
        **state.raw_zoning_context,
        "normalized_address": state.normalized_address,
        "property_context": state.property_record,
        "zoning_context": state.raw_zoning_context,
    }, session)
    answer = handle_base_zoning_question(load_canonical_state(session), "What is the base zoning?")
    assert "R-1 Neighborhood Housing District" in answer
    assert "No redevelopment plan was detected" in answer
    for forbidden in ("{", "'location':", "internal reference hidden", "layer_matches"):
        assert forbidden not in answer


def test_cross_property_fingerprint_discards_stale_scenarios():
    session = {}
    state_a = _r1_state().model_copy(update={
        "development_scenarios": {"maximum_by_right": {"unit_range": [12, 14]}},
        "current_scenario_fingerprint": "address-a",
        "development_options_fingerprint": "address-a",
        "feasibility_ready": True,
    })
    store_current_property_state(session, state_a)
    restored = load_current_property_state(session)
    assert restored.development_scenarios == {}
    assert restored.feasibility_ready is False
    assert restored.current_scenario_fingerprint is None
    assert restored.development_options_fingerprint is None


def test_base_zone_confidence_never_claims_controlling_rdp():
    finding = DevelopmentFinding(
        category="maximum_stories", finding="Three stories.", status="permitted",
        confidence="high", rule_verified=True, source_ids=["ldo"],
    )
    assessment = _public_confidence_assessment(
        zoning=ZoningRecord(base_zone="R-1"), controlling_rdp=None,
        bundle_error=None, findings=[finding], missing=[], calculations={}, blocked=False,
    )
    reasons = " ".join(assessment.public_reasons)
    assert "base zoning district was verified as R-1" in reasons
    assert "No redevelopment plan was detected" in reasons
    assert "controlling redevelopment-plan" not in reasons


def test_ask_development_route_reuses_canonical_phase16_without_lookup(monkeypatch):
    import src.unified_property_question as unified
    from tests.test_property_question_development_analysis import _analysis

    monkeypatch.setattr(
        unified, "generate_development_analysis",
        lambda _address: pytest.fail("canonical Phase 16 must prevent a second address lookup"),
    )
    response = unified.answer_unified_property_question(
        address="x",
        question="What can I build here?",
        development_analysis=_analysis(),
    )
    assert response.response_type == "development_analysis"
    assert response.development_analysis.analysis_title == "Preliminary Development Analysis"
    source = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
    assert '"Render Phase 16 inside the unified property Answer region."' not in source


def test_ask_rejects_existing_phase16_for_another_address(monkeypatch):
    import src.unified_property_question as unified
    from tests.test_property_question_development_analysis import _analysis

    monkeypatch.setattr(
        unified, "generate_development_analysis",
        lambda _address: pytest.fail("an address mismatch must fail closed before a new lookup"),
    )
    with pytest.raises(ValueError, match="EXISTING_DEVELOPMENT_ANALYSIS_ADDRESS_MISMATCH"):
        unified.answer_unified_property_question(
            address="130 Central Ave, Jersey City",
            question="What can I build here?",
            development_analysis=_analysis(),
        )


def test_ask_builds_partial_phase16_from_resolved_context_without_address_lookup(monkeypatch):
    import src.unified_property_question as unified

    monkeypatch.setattr(
        unified, "generate_development_analysis",
        lambda _address: pytest.fail("resolved canonical context must prevent address-only analysis"),
    )
    response = unified.answer_unified_property_question(
        address="130 Central Ave",
        question="What can I build here?",
        zoning_context={
            "location": {"matched_address": "130 Central Ave", "input_address": "130 Central Ave"},
            "parcel": {"lot_area_sqft": 2500},
            "base_zoning": {"zone": "R-1", "name": "Neighborhood Housing"},
            "redevelopment_plan": {"plan": None},
            "overlays": [],
            "historic_district": None,
        },
    )
    assert response.response_type == "development_analysis"
    assert response.development_analysis.applicable_zoning.base_zoning == "R-1"
