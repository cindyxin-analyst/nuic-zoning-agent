import pytest
from pydantic import ValidationError

from src.schemas.development_analysis import DevelopmentAnalysis
from src.schemas.property import ZoningRecord
from src.services.development_analysis_service import build_development_analysis
from tests.phase16_helpers import assertion, base_resolution, property_record, validation


def test_sources_are_stable_deduplicated_used_and_registry_grounded():
    shared = assertion("max_stories", 3)
    coverage = assertion("max_lot_coverage_pct", 60.0)
    result = build_development_analysis(
        address="1 Test Street",
        property_record=property_record(),
        zoning_record=ZoningRecord(base_zone="R-1"),
        validation_result=validation(shared, coverage),
        applicable_documents=base_resolution(),
    )
    dumped = result.model_dump(mode="json")
    ids = [item["source_id"] for item in dumped["sources"]]
    referenced = {
        source_id
        for finding in dumped["potential_development"] + dumped["development_standards"]
        for source_id in finding["source_ids"]
    } | {
        source_id
        for calculation in dumped["calculations"].values()
        for source_id in calculation["source_ids"]
    }
    assert len(ids) == len(set(ids))
    assert set(ids) == referenced
    assert all("official_url" not in item for item in dumped["sources"])


def test_schema_rejects_unknown_source_reference_and_unused_source():
    base = {
        "analysis_status": "partial",
        "property_summary": {
            "input_address": "x", "normalized_address": "x", "parcel_verified": False
        },
        "applicable_zoning": {
            "base_zoning": "Unknown",
            "redevelopment_plan": "None identified based on available records",
            "historic_district": "Unknown",
            "overlay": "Unknown",
        },
        "potential_development": [],
        "development_standards": [],
        "calculations": {
            key: {
                "name": key,
                "status": "not_calculable",
                "explanation": "missing",
                "confidence": "low",
            }
            for key in ("maximum_footprint", "gross_envelope", "estimated_unit_capacity")
        },
        "risks": [],
        "missing_information": [],
        "overall_confidence": "low",
        "disclaimer": "Preliminary.",
    }
    with pytest.raises(ValidationError, match="Unused sources"):
        DevelopmentAnalysis.model_validate(
            {**base, "sources": [{"source_id": "unused", "document": "Official"}]}
        )
    with pytest.raises(ValidationError, match="Unknown source IDs"):
        DevelopmentAnalysis.model_validate(
            {
                **base,
                "potential_development": [{
                    "category": "use",
                    "finding": "Potential use.",
                    "status": "permitted",
                    "confidence": "low",
                    "source_ids": ["missing"],
                }],
                "sources": [],
            }
        )
