from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.agent.orchestrator import resolve_property


PROJECT_ROOT = Path(__file__).resolve().parents[1]

TEST_CASES_FILE = (
    PROJECT_ROOT
    / "data"
    / "test_cases.json"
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
def test_address_to_correct_parcel(
    case: dict,
) -> None:
    property_record = resolve_property(
        case["address"]
    )

    assert property_record.block == (
        case["expected_block"]
    )

    assert property_record.lot == (
        case["expected_lot"]
    )
