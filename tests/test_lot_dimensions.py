from __future__ import annotations

import pytest

from src.parcel_dimensions import parse_lot_description


@pytest.mark.parametrize(
    (
        "raw_value",
        "expected_width",
        "expected_depth",
    ),
    [
        ("40.46X104.93", 40.46, 104.93),
        ("40.46 X 104.93", 40.46, 104.93),
        ("25x100", 25.0, 100.0),
        ("25 X 100", 25.0, 100.0),
        ("25' X 100'", 25.0, 100.0),
        ("25 FT X 100 FT", 25.0, 100.0),
        ("25 × 100", 25.0, 100.0),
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
    lot_width_ft, lot_depth_ft = (
        parse_lot_description(raw_value)
    )

    assert lot_width_ft == expected_width
    assert lot_depth_ft == expected_depth

