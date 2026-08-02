from pathlib import Path

from fastapi.testclient import TestClient

import app as production_entrypoint
import src.development_analysis_api as endpoint_module
from src.schemas.development_analysis import DevelopmentAnalysis
from src.services.development_analysis_service import _stable_source_id


def _blocked_response() -> DevelopmentAnalysis:
    calculation = {
        "name": "Unavailable",
        "status": "not_calculable",
        "explanation": "Verified dependencies are missing.",
        "confidence": "low",
    }
    return DevelopmentAnalysis(
        analysis_status="blocked",
        property_summary={
            "input_address": "Production input",
            "normalized_address": "Production input",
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
            "maximum_footprint": calculation,
            "gross_envelope": calculation,
            "estimated_unit_capacity": calculation,
        },
        risks=["Requires human review."],
        missing_information=["Controlling zoning"],
        sources=[],
        overall_confidence="low",
        disclaimer="Preliminary.",
    )


def test_production_app_entrypoint_registers_phase16_router(monkeypatch):
    monkeypatch.setattr(
        endpoint_module,
        "generate_development_analysis",
        lambda _address: _blocked_response(),
    )
    paths = {route.path for route in production_entrypoint.app.routes}
    assert "/api/v1/development-analysis" in paths
    response = TestClient(production_entrypoint.app).post(
        "/api/v1/development-analysis",
        json={"address": "Any production address"},
    )
    assert response.status_code == 200
    assert response.json()["analysis_status"] == "blocked"


def test_phase16_production_modules_do_not_import_tests_or_embed_fixture_logic():
    paths = (
        Path("src/services/development_analysis_service.py"),
        Path("src/development_analysis_api.py"),
        Path("src/api.py"),
    )
    combined = "\n".join(path.read_text(encoding="utf-8") for path in paths)
    assert "tests." not in combined
    assert "phase16_helpers" not in combined
    assert "1 Test Street" not in combined
    assert "285 Liberty" not in combined
    assert "127-129 Warner" not in combined
    assert "2859 Kennedy" not in combined
    assert "if address ==" not in combined


def test_stable_source_id_normalizes_unicode_case_whitespace_and_numeric_pages():
    first = _stable_source_id(
        "JACKSON_HILL_RDP",
        " § 10\u00a0–  Bulk Standards ",
        10.0,
        "Maximum   height is  five stories.",
    )
    second = _stable_source_id(
        "jackson_hill_rdp",
        "§ 10 – bulk standards",
        10,
        " maximum height is five stories. ",
    )
    assert first == second
    assert first.startswith("src_")
    assert len(first) == 20


def test_distinct_source_locators_keep_distinct_stable_ids():
    assert _stable_source_id("doc", "§10", 1, "text") != _stable_source_id(
        "doc", "§11", 1, "text"
    )
