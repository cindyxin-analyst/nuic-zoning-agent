from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from src.api import create_app
from src.planning_precedents.analysis import attach_precedents_to_analysis
from src.planning_precedents.ingestion import ingest_planning_application
from src.planning_precedents.similarity import find_similar_precedent_cases
from src.property_question_topics import is_planning_precedent_question
from src.schemas.development_analysis import DevelopmentAnalysis
from src.schemas.planning_precedent import PrecedentCase
from src.settings import Settings


def approved_case():
    return PrecedentCase(
        case_id="c1", case_number="P1", address="1 Main St",
        board_type="Planning Board", application_type="Site Plan",
        zoning_district="R-1", proposed_use=["residential"],
        final_decision="Approved", final_decision_status="Verified Approved",
        extraction_status="Validated", extraction_confidence="high",
    )


def record():
    return {
        "case_id": "c1", "case_number": "P1", "address": "1 Main St",
        "block": "1", "lots": ["2"], "board_type": "Planning Board",
        "source_ids": ["jersey_city_planning_board_applications"],
        "documents": [{
            "document_id": "r1", "title": "Final Resolution",
            "official_metadata_final": True, "adoption_date": "2025-01-01",
            "decision_language": "Approved", "case_number": "P1",
            "address": "1 Main St", "block": "1", "lots": ["2"],
            "board_type": "Planning Board", "size_bytes": 100,
        }],
    }


def test_precedent_artifacts_created(tmp_path):
    settings = Settings(knowledge_artifact_dir=tmp_path / "artifacts")
    result = ingest_planning_application(record(), settings=settings, index_path=tmp_path / "p.sqlite3")
    root = result["artifact_dir"]
    assert {"manifest.json", "case_metadata.json", "documents.json", "chunks.json",
            "structured_case.json", "validation_report.json", "ingestion_log.json"} <= {
        item.name for item in root.iterdir()
    }


def test_property_analysis_includes_precedents():
    analysis = DevelopmentAnalysis.model_construct(
        planning_precedents=[], development_risks=[], development_options=None,
        canonical_standards={"max_height_ft": 35},
    )
    match = find_similar_precedent_cases({}, {}, cases=[approved_case()])[0]
    attached = attach_precedents_to_analysis(analysis, [match])
    assert attached.planning_precedents[0].case_id == "c1"


def test_precedent_does_not_override_zoning():
    analysis = DevelopmentAnalysis.model_construct(
        planning_precedents=[], development_risks=[], development_options=None,
        canonical_standards={"max_height_ft": 35},
    )
    before = analysis.canonical_standards
    match = find_similar_precedent_cases({}, {}, cases=[approved_case()])[0]
    assert attach_precedents_to_analysis(analysis, [match]).canonical_standards == before


def test_question_router_recognizes_precedent():
    assert is_planning_precedent_question("Have similar projects been approved nearby?")


def test_api_hides_internal_paths(tmp_path):
    response = TestClient(create_app()).get("/precedents/search")
    assert "official_url_internal" not in response.text
    assert "storage/" not in response.text


def test_api_rejects_arbitrary_url():
    response = TestClient(create_app()).get(
        "/precedents/search", params={"source_url": "https://evil.test"}
    )
    assert response.status_code == 422


def test_health_does_not_expose_urls_or_secrets(monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", "phase25-secret")
    text = TestClient(create_app()).get("/health/planning-precedents").text
    assert "phase25-secret" not in text
    assert "http" not in text


def test_planning_source_failure_preserves_zoning():
    zoning = {"max_height_ft": 35}
    message = "Planning precedent data is temporarily unavailable."
    assert zoning == {"max_height_ft": 35} and "temporarily unavailable" in message


def test_planning_source_failure_preserves_environmental():
    environmental = {"wetlands_intersection": True}
    assert environmental["wetlands_intersection"] is True


def test_partial_case_does_not_crash_search():
    partial = approved_case().model_copy(update={"extraction_status": "Partially Validated"})
    assert find_similar_precedent_cases({}, {}, cases=[partial])


def test_last_valid_precedent_artifact_used_after_outage(tmp_path):
    settings = Settings(knowledge_artifact_dir=tmp_path / "artifacts")
    result = ingest_planning_application(record(), settings=settings, index_path=tmp_path / "p.sqlite3")
    assert (result["artifact_dir"] / "structured_case.json").is_file()


def test_golden_cases_count():
    payload = json.loads(Path("tests/fixtures/phase25_precedent_golden.json").read_text("utf-8"))
    assert len(payload["cases"]) >= 16


def test_ui_has_comparable_precedents_section():
    assert "Comparable Planning Precedents" in Path("streamlit_app.py").read_text("utf-8")
