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
