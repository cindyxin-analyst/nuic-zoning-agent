import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import src.development_analysis_api as api
from src.api import app as production_app
from src.schemas.development_analysis import DevelopmentAnalysis


def test_endpoint_validates_request_and_serializes(monkeypatch):
    result = DevelopmentAnalysis(
        analysis_status="blocked",
        property_summary={
            "input_address": "1 Test St",
            "normalized_address": "1 Test St",
            "parcel_verified": False,
        },
        applicable_zoning={
            "base_zoning": "Unknown",
            "redevelopment_plan": "None identified based on available records",
            "historic_district": "Unknown",
            "overlay": "Unknown",
        },
        potential_development=[],
        development_standards=[],
        calculations={
            key: {
                "name": key,
                "status": "not_calculable",
                "explanation": "Missing inputs.",
                "confidence": "low",
            }
            for key in (
                "maximum_footprint",
                "gross_envelope",
                "estimated_unit_capacity",
            )
        },
        risks=["Unresolved"],
        missing_information=[],
        sources=[],
        overall_confidence="low",
        disclaimer="Preliminary.",
    )
    monkeypatch.setattr(api, "generate_development_analysis", lambda address: result)
    assert api.development_analysis_endpoint({"address": "1 Test St"})["analysis_status"] == "blocked"
    with pytest.raises(ValidationError):
        api.development_analysis_endpoint({"address": "1 Test St", "document_id": "x"})


def _response(status="partial"):
    return DevelopmentAnalysis(
        analysis_status=status,
        property_summary={
            "input_address": "1 Test St",
            "normalized_address": "1 Test St",
            "parcel_verified": False,
        },
        applicable_zoning={
            "base_zoning": "Unknown",
            "redevelopment_plan": "None identified based on available records",
            "historic_district": "Unknown",
            "overlay": "Unknown",
        },
        potential_development=[],
        development_standards=[],
        calculations={
            key: {
                "name": key,
                "status": "not_calculable",
                "explanation": "Missing inputs.",
                "confidence": "low",
            }
            for key in (
                "maximum_footprint",
                "gross_envelope",
                "estimated_unit_capacity",
            )
        },
        risks=["Requires human review."],
        missing_information=[],
        sources=[],
        overall_confidence="low",
        disclaimer="Preliminary.",
    )


@pytest.mark.parametrize("status", ["complete", "partial", "blocked"])
def test_real_fastapi_route_returns_typed_200(monkeypatch, status):
    monkeypatch.setattr(api, "generate_development_analysis", lambda _address: _response(status))
    response = TestClient(production_app).post(
        "/api/v1/development-analysis", json={"address": "1 Test St"}
    )
    assert response.status_code == 200
    assert DevelopmentAnalysis.model_validate(response.json()).analysis_status == status


def test_real_fastapi_route_rejects_empty_and_extra_fields():
    client = TestClient(production_app)
    assert client.post("/api/v1/development-analysis", json={"address": ""}).status_code == 422
    assert client.post(
        "/api/v1/development-analysis",
        json={"address": "1 Test St", "candidate_assertions": []},
    ).status_code == 422


def test_real_fastapi_server_error_is_sanitized(monkeypatch):
    monkeypatch.setattr(
        api,
        "generate_development_analysis",
        lambda _address: (_ for _ in ()).throw(
            RuntimeError("internal_trace secret stack detail")
        ),
    )
    response = TestClient(production_app, raise_server_exceptions=False).post(
        "/api/v1/development-analysis", json={"address": "1 Test St"}
    )
    assert response.status_code == 500
    body = response.json()
    assert body == {
        "detail": "The preliminary development analysis could not be completed."
    }
    assert "internal_trace" not in response.text
