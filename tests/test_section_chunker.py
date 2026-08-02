from src.section_chunker import (
    detect_heading_level,
    match_known_heading,
)


def test_measurement_is_not_heading():
    item = {
        "kind": "line",
        "text": "15 feet",
        "font_size": 14,
        "is_bold": True,
    }

    assert (
        detect_heading_level(
            item,
            body_font_size=10,
        )
        is None
    )


def test_body_sentence_is_not_heading():
    item = {
        "kind": "line",
        "text": (
            "complies with the following "
            "bulk standards:"
        ),
        "font_size": 14,
        "is_bold": True,
    }

    assert (
        detect_heading_level(
            item,
            body_font_size=10,
        )
        is None
    )


def test_long_sentence_is_not_heading():
    item = {
        "kind": "line",
        "text": (
            "zone by the amount necessary to "
            "fulfill deed restrictions requiring "
            "any future development"
        ),
        "font_size": 14,
        "is_bold": True,
    }

    assert (
        detect_heading_level(
            item,
            body_font_size=10,
        )
        is None
    )


def test_numbered_heading_is_recognized():
    heading, remainder = (
        match_known_heading(
            "7) Lot Size and "
            "Dimension Requirements"
        )
    )

    assert (
        heading
        == "Lot Size and Dimension Requirements"
    )

    assert remainder is None


def test_inline_heading_is_split():
    heading, remainder = (
        match_known_heading(
            "C) Affordable Housing Requirements: "
            "Developers will be required to "
            "provide affordable units."
        )
    )

    assert (
        heading
        == "Affordable Housing Requirements"
    )

    assert remainder is not None
    assert "Developers" in remainder