from __future__ import annotations

import pytest

from src.property_qa import PropertyQAError, answer_property_question
from src.schemas.property import PropertyRecord, ZoningRecord
from src.schemas.property_qa import PropertyQuestionResolutionMode


def test_address_only_does_not_implicitly_use_fixture_in_production_mode():
    with pytest.raises(PropertyQAError, match="test_fixture mode"):
        answer_property_question(
            address="285 Liberty Ave, Jersey City, NJ",
            question="What can I build here?",
        )


def test_fixture_mode_must_be_explicit():
    response = answer_property_question(
        address="285 Liberty Ave, Jersey City, NJ",
        question="What can I build here?",
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
        top_k_per_topic=1,
    )

    assert response.property_context_summary.base_zoning["zone"] == "R-1"


def test_provided_context_takes_precedence_over_address_fixture():
    response = answer_property_question(
        address="285 Liberty Ave, Jersey City, NJ",
        question="How many stories are allowed?",
        property_record=PropertyRecord(
            normalized_address="Provided Context Address, Jersey City, NJ",
            source_name="provided_context_test",
        ),
        zoning_record=ZoningRecord(base_zone="R-3", source_names=["provided_context_test"]),
        top_k_per_topic=5,
    )

    assert response.normalized_address == "Provided Context Address, Jersey City, NJ"
    assert response.property_context_summary.base_zoning["zone"] == "R-3"
    assert "§345-43" in response.answer


def test_streamlit_source_resets_property_answer_on_address_change():
    source = __import__("pathlib").Path("streamlit_app.py").read_text(encoding="utf-8")
    assert 'st.session_state.pop("property_answer", None)' in source
    assert "zoning_context=result" in source
