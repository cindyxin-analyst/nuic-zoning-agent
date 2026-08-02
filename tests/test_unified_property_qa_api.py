from __future__ import annotations

import pytest

from src.property_qa import property_question_endpoint


def test_property_question_endpoint_accepts_address_and_question_only():
    response = property_question_endpoint(
            {
                "address": "285 Liberty Ave, Jersey City, NJ",
                "question": "What can I build here?",
                "resolution_mode": "test_fixture",
            }
    )

    assert response["answer"]
    assert response["supporting_sources"]
    assert "document_id" not in {"address", "question"}


def test_property_question_endpoint_rejects_document_id_in_request():
    with pytest.raises(ValueError):
        property_question_endpoint(
            {
                "address": "285 Liberty Ave, Jersey City, NJ",
                "question": "What can I build here?",
                "resolution_mode": "test_fixture",
                "document_id": "jersey_city_ldo",
            }
        )
