from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.agent.orchestrator import (
    resolve_property_zoning,
)
from src.tools.zoning_tool import (
    _normalize_subdistrict,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

TEST_CASES_FILE = (
    PROJECT_ROOT
    / "data"
    / "zoning_test_cases.json"
)


with TEST_CASES_FILE.open(
    "r",
    encoding="utf-8",
) as file:
    TEST_CASES = json.load(file)


@pytest.mark.parametrize(
    "case",
    TEST_CASES,
    ids=lambda case: case["address"],
)
@pytest.mark.live_network
def test_address_to_zoning_framework(
    case: dict,
) -> None:
    _, zoning_record = resolve_property_zoning(
        case["address"]
    )

    assert zoning_record.base_zone == (
        case["expected_base_zone"]
    )

    assert zoning_record.redevelopment_plan == (
        case["expected_redevelopment_plan"]
    )

    assert zoning_record.subdistrict == (
        case["expected_subdistrict"]
    )

    assert zoning_record.historic_district == (
        case["expected_historic_district"]
    )

    assert zoning_record.overlay_zones == (
        case["expected_overlay_zones"]
    )


def test_jackson_hill_subdistrict_alias() -> None:
    registry = {
        "subdistrict_aliases": {
            (
                "JACKSON HILL REDEVELOPMENT PLAN|"
                "NEIGHBORHOOD MIXED USE"
            ): "Zone 1 - Neighborhood Mixed Use"
        }
    }

    result = _normalize_subdistrict(
        raw_subdistrict="Neighborhood Mixed Use",
        redevelopment_plan=(
            "Jackson Hill Redevelopment Plan"
        ),
        registry=registry,
    )

    assert result == (
        "Zone 1 - Neighborhood Mixed Use"
    )
