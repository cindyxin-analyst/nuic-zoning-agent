from __future__ import annotations

import pytest

from src.parcel_dimensions import (
    fetch_lot_dimensions,
    parse_lot_description,
)


@pytest.mark.parametrize(
    ("raw_value", "expected_width", "expected_depth"),
    [
        ("40.46X104.93", 40.46, 104.93),
        ("25 X 100", 25.0, 100.0),
        ("25x100", 25.0, 100.0),
        ("25' X 100'", 25.0, 100.0),
        ("IRREGULAR", None, None),
        ("", None, None),
        (None, None, None),
    ],
)
def test_parse_lot_description(
    raw_value,
    expected_width,
    expected_depth,
):
    width, depth = parse_lot_description(raw_value)

    assert width == expected_width
    assert depth == expected_depth


@pytest.mark.live_network
def test_fetch_26_cator_ave_dimensions():
    result = fetch_lot_dimensions(
        block="28903",
        lot="12",
    )

    assert result["lot_description"] == "40.46X104.93"
    assert result["lot_width_ft"] == pytest.approx(
        40.46,
        abs=0.01,
    )
    assert result["lot_depth_ft"] == pytest.approx(
        104.93,
        abs=0.01,
    )
