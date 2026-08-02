import pytest

from src.tiered_development_standards import (
    extract_tiered_height_standard,
    parse_lot_area_range,
    parse_story_height_pair,
)
from tests.tiered_height_helpers import STANDARD_TEXT, TRANSIT_TEXT, tables


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0 to 3,999", (0.0, 3999.0)),
        ("4,000 to 8,999", (4000.0, 8999.0)),
        ("20,000 and up", (20000.0, None)),
        ("9,000+", (9000.0, None)),
    ],
)
def test_generic_lot_area_range_parser(text, expected):
    assert parse_lot_area_range(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("3 / 35'", (3, 35.0)),
        ("5 stories / 55 feet", (5, 55.0)),
        ("6/65 ft", (6, 65.0)),
        ("8 stories (85 feet)", (8, 85.0)),
    ],
)
def test_story_height_pair_parser_keeps_units_in_correct_columns(text, expected):
    assert parse_story_height_pair(text) == expected


def test_table_1_1_all_rows_and_columns_are_preserved():
    standard, _ = tables()
    assert [
        (
            item.lot_area_min_sqft, item.lot_area_max_sqft,
            item.minimum_stories, item.minimum_height_ft,
            item.maximum_stories, item.maximum_height_ft,
        )
        for item in standard.tiers
    ] == [
        (0, 3999, 3, 35, 4, 45),
        (4000, 8999, 3, 35, 5, 55),
        (9000, 19999, 4, 45, 6, 65),
        (20000, None, 4, 45, 8, 85),
    ]
    assert all(item.raw_excerpt and item.normalized_table_excerpt for item in standard.tiers)


def test_table_1_2_condition_and_rows_are_preserved():
    _, transit = tables()
    assert transit.applicability_type == "transit_proximity"
    assert transit.transit_distance_ft == 1000
    assert transit.transit_system == "Hudson-Bergen Light Rail"
    assert transit.applies_when_partly_or_wholly_within_distance
    assert [(item.maximum_stories, item.maximum_height_ft) for item in transit.tiers] == [
        (6, 65), (8, 85)
    ]


def test_ambiguous_or_unsupported_rows_fail_closed():
    with pytest.raises(ValueError, match="no unambiguous"):
        extract_tiered_height_standard(
            "Lot area 0 to 3,999. Values: 7 stories and 75 feet.",
            zone_name="Zone",
            source_id="x",
            page_start=1,
        )
