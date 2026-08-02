from fastapi.testclient import TestClient

import src.property_question_api as api
from src.api import app
from tests.test_property_question_development_analysis import _analysis


def test_real_unified_endpoint_returns_development_analysis(monkeypatch):
    monkeypatch.setattr(
        api,
        "answer_unified_property_question",
        lambda **_kwargs: __import__(
            "src.schemas.property_question_response",
            fromlist=["PropertyQuestionResponse"],
        ).PropertyQuestionResponse(
            response_type="development_analysis",
            development_analysis=_analysis(),
        ),
    )
    response = TestClient(app).post(
        "/api/v1/property-question",
        json={
            "address": "Any address",
            "question": "What can I build here?",
            "intent_override": "development_analysis",
        },
    )
    assert response.status_code == 200
    assert response.json()["response_type"] == "development_analysis"
    assert response.json()["development_analysis"]["analysis_title"] == "Preliminary Development Analysis"


def test_unified_endpoint_request_is_strict():
    client = TestClient(app)
    assert client.post(
        "/api/v1/property-question",
        json={"address": "", "question": "What can I build?"},
    ).status_code == 422
    assert client.post(
        "/api/v1/property-question",
        json={
            "address": "x",
            "question": "What can I build?",
            "candidate_assertions": [],
        },
    ).status_code == 422
