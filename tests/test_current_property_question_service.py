from pathlib import Path

import pytest

from src.current_property_question import (
    answer_current_property_question,
    classify_current_property_question,
)
from src.current_property_state import build_current_property_state, build_property_question_context
from src.schemas.current_property import CurrentPropertyAnswer, CurrentPropertyQuestionIntent


def _state():
    return build_current_property_state("130 Central Ave", {
        "location": {"matched_address": "130 Central Ave"},
        "parcel": {"block": "1903", "lot": "24", "lot_area_sqft": 2500},
        "base_zoning": {"zone": "R-1", "name": "Neighborhood Housing"},
        "redevelopment_plan": {"plan": None},
        "overlays": [],
        "historic_district": None,
        "development_analysis": {"analysis_title": "Preliminary Development Analysis"},
        "development_scenarios": {"maximum_by_right": {"unit_range": [2, 3]}},
    })


@pytest.mark.parametrize(("question", "expected"), [
    ("What is the base zoning?", CurrentPropertyQuestionIntent.PROPERTY_LOOKUP),
    ("How many stories are allowed?", CurrentPropertyQuestionIntent.REGULATORY_RULE),
    ("What can I build here?", CurrentPropertyQuestionIntent.WHAT_CAN_I_BUILD),
    ("How can I build more units here?", CurrentPropertyQuestionIntent.FEASIBILITY),
    ("What should I do next?", CurrentPropertyQuestionIntent.PLANNING_FOLLOWUP),
])
def test_intent_first_routing(question, expected):
    assert classify_current_property_question(question) is expected


def test_projection_contains_all_downstream_state_and_maps_base_zone():
    context = build_property_question_context(_state())
    assert context.base_zone == "R-1"
    assert context.base_zone_name == "Neighborhood Housing"
    assert context.development_analysis["analysis_title"] == "Preliminary Development Analysis"
    assert context.development_scenarios["maximum_by_right"]["unit_range"] == [2, 3]


def test_lookup_answer_is_public_natural_language_not_state_repr():
    answer = answer_current_property_question("What is the base zoning?", _state())
    assert isinstance(answer, CurrentPropertyAnswer)
    assert answer.direct_answer == "The property is in the R-1 Neighborhood Housing District."
    serialized = answer.direct_answer
    for forbidden in ("{", "'location'", "latitude", "internal reference hidden"):
        assert forbidden not in serialized


@pytest.mark.parametrize(("question", "fragment"), [
    ("Does a redevelopment plan apply?", "No redevelopment plan"),
    ("Which overlays apply?", "No mapped overlay"),
    ("Is this property in a historic district?", "No historic district"),
    ("What is the block and lot?", "Block 1903, Lot 24"),
    ("What is the parcel area?", "2,500 square feet"),
])
def test_property_facts_are_answered_without_rules_or_scenarios(question, fragment):
    state = _state().model_copy(update={"rules_ready": False, "feasibility_ready": False})
    answer = answer_current_property_question(question, state)
    assert fragment in answer.direct_answer
    assert "{" not in answer.direct_answer


def test_ask_and_inquire_adapters_use_canonical_service():
    ask = Path("streamlit_app.py").read_text(encoding="utf-8")
    inquire = Path("src/conversation/streamlit_adapter.py").read_text(encoding="utf-8")
    assert "answer_current_property_question(question, current)" in ask
    assert "updated, response = answer_current_property_question(" in inquire
