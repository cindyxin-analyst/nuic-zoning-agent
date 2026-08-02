from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from shapely.geometry import shape

from src.environmental.service import (
    derive_environmental_review_requirements, environmental_scenario_risks,
)
from src.schemas.environmental import ConstraintFinding, EnvironmentalConstraintResult
from src.spatial.environmental_geometry import (
    EnvironmentalGeometryError, calculate_affected_parcel_percent,
    calculate_distance_ft, calculate_intersection_area, normalize_geometry,
)


SQUARE_3424 = {"type": "Polygon", "coordinates": [[[0, 0], [100, 0], [100, 100], [0, 100], [0, 0]]]}


def test_environmental_result_schema():
    result = EnvironmentalConstraintResult(parcel_id="1", geometry_crs="EPSG:3424")
    assert result.overall_status == "Not Verified"
    assert result.wetlands_intersection is None


def test_constraint_finding_status_values():
    for status in ("Verified Present", "Verified Not Present", "Not Verified",
                   "Source Unavailable", "Requires Review", "Not Applicable"):
        assert ConstraintFinding(
            constraint_type="x", status=status, finding="x",
            development_implication="x", required_confirmation="x",
        ).status == status
    with pytest.raises(ValidationError):
        ConstraintFinding(constraint_type="x", status="No", finding="x",
                          development_implication="x", required_confirmation="x")


def test_geometry_projection_to_local_crs():
    geo = {"type": "Polygon", "coordinates": [[[-74.05, 40.72], [-74.0499, 40.72],
            [-74.0499, 40.7201], [-74.05, 40.7201], [-74.05, 40.72]]]}
    normalized = normalize_geometry(geo)
    assert normalized.calculation_crs == "EPSG:3424"
    assert shape(normalized.geometry).area > 0


def test_area_calculated_in_square_feet():
    feature = {"type": "Polygon", "coordinates": [[[0, 0], [50, 0], [50, 100], [0, 100], [0, 0]]]}
    assert calculate_intersection_area(SQUARE_3424, feature) == 5000


def test_distance_calculated_in_feet():
    point = {"type": "Point", "coordinates": [110, 50]}
    assert calculate_distance_ft(SQUARE_3424, point) == 10


def test_invalid_geometry_fails_closed():
    with pytest.raises(EnvironmentalGeometryError):
        normalize_geometry({"type": "Polygon", "coordinates": []})


def test_geometry_repair_records_warning():
    bowtie = {"type": "Polygon", "coordinates": [[[0, 0], [2, 2], [0, 2], [2, 0], [0, 0]]]}
    result = normalize_geometry(bowtie, source_crs="EPSG:3424")
    assert result.warnings


def test_percent_clamped_zero_to_one_hundred():
    assert calculate_affected_parcel_percent(-1, 100) == 0
    assert calculate_affected_parcel_percent(200, 100) == 100


def test_environmental_review_derivation():
    finding = ConstraintFinding(
        constraint_type="Wetlands", status="Verified Present", finding="present",
        development_implication="review", required_confirmation="confirm",
    )
    permits, agencies, professionals = derive_environmental_review_requirements([finding])
    assert "may be required" in permits[0]
    assert agencies and professionals


def test_scenario_risk_uses_environmental_constraints():
    result = EnvironmentalConstraintResult(findings=[ConstraintFinding(
        constraint_type="FEMA flood", status="Verified Present", finding="present",
        development_implication="review", required_confirmation="confirm",
    )], overall_status="Verified")
    assert environmental_scenario_risks(result, scenario_name="Upside")[0].severity == "high"


def test_golden_environmental_cases_present():
    payload = json.loads(Path("tests/fixtures/phase24_environmental_golden.json").read_text("utf-8"))
    assert len(payload["cases"]) >= 14
    assert payload["calculation_crs"] == "EPSG:3424"
