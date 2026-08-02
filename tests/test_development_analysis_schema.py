import pytest
from pydantic import ValidationError

from src.schemas.development_analysis import (
    DevelopmentAnalysis,
    DevelopmentCalculation,
    DevelopmentFinding,
)


def test_models_are_typed_and_forbid_internal_fields():
    finding = DevelopmentFinding(
        category="parking",
        finding="Parking requires review.",
        status="requires_review",
        confidence="low",
    )
    calculation = DevelopmentCalculation(
        name="Footprint",
        status="not_calculable",
        explanation="Coverage is missing.",
        confidence="low",
    )
    analysis = DevelopmentAnalysis(
        analysis_status="partial",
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
        potential_development=[finding],
        development_standards=[finding],
        calculations={
            "maximum_footprint": calculation,
            "gross_envelope": calculation,
            "estimated_unit_capacity": calculation,
        },
        risks=[],
        missing_information=[],
        sources=[],
        overall_confidence="low",
        disclaimer="Preliminary.",
    )
    assert analysis.analysis_title == "Preliminary Development Analysis"
    with pytest.raises(ValidationError):
        DevelopmentFinding(
            category="x",
            finding="x",
            status="approved",
            confidence="low",
        )
    with pytest.raises(ValidationError):
        DevelopmentAnalysis.model_validate(
            {**analysis.model_dump(), "raw_score": 99}
        )
