from src.section_hierarchy import SectionHierarchyParser, parse_zone_heading


def test_zone_heading_variants_are_generic():
    for heading in (
        "ZONE 3: COMMERCIAL CENTER",
        "Zone 3 - Commercial Center",
        "C) ZONE 3: COMMERCIAL CENTERthan 65 feet in height.",
        "C) Z O N E 3 : COMMERCIAL CENTER",
    ):
        parsed = parse_zone_heading(heading)
        assert parsed
        assert parsed[1] == "zone_3"
        assert parsed[2] == "Commercial Center"


def test_section_collection_stops_at_next_peer_zone():
    sections = SectionHierarchyParser().parse(
        [
            "ZONE 2: LOW RISE",
            "Zone two rule",
            "C) ZONE 3: COMMERCIAL CENTERthan 65 feet in height.",
            "Zone three permitted uses",
            "continued on next page",
            "ZONE 4: NEIGHBORHOOD MIXED USE",
            "Zone four rule",
        ]
    )
    zone3 = next(section for section in sections if section.zone_id == "zone_3")
    assert "continued on next page" in zone3.text
    assert "Zone two rule" not in zone3.text
    assert "Zone four rule" not in zone3.text

