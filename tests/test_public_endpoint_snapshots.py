from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal, get_args, get_origin

from fastapi.testclient import TestClient

from src.api import create_app
from src.schemas.development_analysis import DevelopmentSource
from src.schemas.property_question_response import (
    PropertyQuestionRequest,
    PropertyQuestionResponse,
    QuestionResponseType,
)


SNAPSHOT = json.loads(
    (Path(__file__).parent / "snapshots" / "property_question_contract_v1.json")
    .read_text(encoding="utf-8")
)


def _kind(annotation: Any) -> str:
    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin is Literal:
        return "string"
    if origin is list:
        return "array"
    if origin is dict:
        return "object"
    if origin is not None and type(None) in args:
        non_none = next(item for item in args if item is not type(None))
        if non_none is str:
            return "string|null"
        if get_origin(non_none) is Literal:
            return "string|null"
        return "object|null"
    if annotation is str:
        return "string"
    return "object"


def test_public_endpoint_path_and_contract_snapshot():
    app = create_app()
    paths = {route.path for route in app.routes}
    assert SNAPSHOT["endpoint"] in paths
    assert {
        name: _kind(field.annotation)
        for name, field in PropertyQuestionRequest.model_fields.items()
    } == SNAPSHOT["request_fields"]
    assert {
        name: _kind(field.annotation)
        for name, field in PropertyQuestionResponse.model_fields.items()
    } == SNAPSHOT["response_fields"]
    assert list(get_args(QuestionResponseType)) == SNAPSHOT["response_types"]
    assert list(
        DevelopmentSource.model_json_schema(mode="serialization")["properties"]
    ) == SNAPSHOT["development_source_fields"]


def test_internal_engine_audit_is_not_in_openapi_or_public_schema():
    app = create_app()
    rendered = json.dumps(app.openapi())
    assert "EvidenceConceptAuditMetadata" not in rendered
    assert "engine_version" not in rendered
    assert "internal_retrieval_url" not in rendered


def test_endpoint_serialization_remains_legacy_compatible(monkeypatch):
    import src.property_question_api as api

    expected = PropertyQuestionResponse(
        response_type="regulatory_route_unresolved",
        question="Parking?",
        normalized_question="parking?",
        address="Fixture",
        answer="Route unresolved.",
        route_diagnostic="Route unresolved.",
    )
    monkeypatch.setattr(api, "answer_unified_property_question", lambda **_kwargs: expected)
    with TestClient(create_app()) as client:
        response = client.post(SNAPSHOT["endpoint"], json={
            "address": "Fixture", "question": "Parking?"
        })
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == set(SNAPSHOT["response_fields"])
    assert payload["response_type"] == "regulatory_route_unresolved"
    assert payload["supporting_sources"] == []


def test_feature_flags_default_off(monkeypatch):
    for name in (
        "NUIC_ENABLE_BUILDABLE_CONCEPT_V1",
        "NUIC_ENABLE_EVIDENCE_SHADOW_MODE",
        "NUIC_ENABLE_PRODUCTION_OCR",
        "NUIC_ENABLE_SOURCE_DRIFT_CHECK",
        "NUIC_ENABLE_GOLDEN_EVALUATION_GATE",
        "NUIC_ENABLE_PRACTICAL_CONCEPT_LAYER",
    ):
        monkeypatch.delenv(name, raising=False)
    from src.ocr_provider import OcrSettings
    assert OcrSettings.from_environment().enabled is False
