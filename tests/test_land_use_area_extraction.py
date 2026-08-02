from src.land_use_areas import (
    DocumentPage,
    canonical_land_use_area,
    extract_land_use_areas,
    normalize_section_heading,
    validate_rule_numeric_grounding,
)


PAGES = [
    DocumentPage(page_number=9, text="""
III. LAND USE PROVISIONS AND BUILDING REQUIREMENTS
A. RESIDENTIAL RE-USE AREA
Permitted uses shall include townhouses and multiple dwellings.
Residential density shall not exceed 50 dwelling units per acre.
Land coverage shall not exceed 40%.
The maximum building height shall not exceed 15 stories or 150 feet.
The minimum building setback shall be 12 feet.
"""),
    DocumentPage(page_number=10, text="""
Each parking space shall contain a minimum 180 square feet.
Landscaping shall cover a minimum 25%.
B. MIXED-USE AREAS
Permitted uses shall include residential, office, retail and service establishments.
Land coverage shall not exceed 80%.
Maximum height shall not exceed 12 stories or 120 feet.
Each parking space shall contain a minimum 180 square feet.
An off-street loading space shall be minimum 12 feet wide and 14 feet clear.
Sign area shall not exceed 25 square feet.
"""),
    DocumentPage(page_number=11, text="""
C. PUBLIC AND QUASI-PUBLIC REUSE AREA
Permitted uses shall include recreational facilities and public health facilities.
Land coverage shall not exceed 80%.
Maximum height shall not exceed 12 stories or 120 feet.
Minimum setback shall be 10 feet.
Rear yard shall be 20 feet.
Screening shall be at least 6 feet.
Each parking space shall contain a minimum 180 square feet.
"""),
]


def test_heading_normalization_aliases_and_cross_page_sections():
    assert normalize_section_heading(" II. MIXED-\nUSE AREAS ") == "mixed use areas"
    assert canonical_land_use_area("Public/Quasi-Public Re-use Area") == "public_quasi_public"
    areas = extract_land_use_areas(PAGES)
    assert [item.area_id for item in areas] == [
        "residential", "mixed_use", "public_quasi_public"
    ]
    assert areas[0].start_page == 9 and areas[0].end_page == 10
    assert "180 square feet" in areas[0].text
    assert "80%" not in areas[0].text


def test_each_area_keeps_its_own_grounded_numeric_rules():
    areas = {item.area_id: item for item in extract_land_use_areas(PAGES)}
    residential = {(item.rule_type, item.value, item.secondary_value) for item in areas["residential"].rules}
    mixed = {(item.rule_type, item.value, item.secondary_value) for item in areas["mixed_use"].rules}
    public = {(item.rule_type, item.value, item.secondary_value) for item in areas["public_quasi_public"].rules}
    assert ("density", 50.0, None) in residential
    assert ("land_coverage", 40.0, None) in residential
    assert ("building_height", 15.0, 150.0) in residential
    assert ("land_coverage", 80.0, None) in mixed
    assert ("building_height", 12.0, 120.0) in mixed
    assert ("setback", 10.0, None) in public
    assert ("rear_yard", 20.0, None) in public
    for area in areas.values():
        assert all(rule.page >= 1 and rule.excerpt for rule in area.rules)
    parking = next(
        item for item in areas["residential"].rules
        if item.rule_type == "parking_space_area"
    )
    assert parking.page == 10


def test_modified_unsupported_numeric_claim_is_rejected():
    rule = next(
        item for area in extract_land_use_areas(PAGES)
        for item in area.rules
        if item.rule_type == "density"
    )
    assert validate_rule_numeric_grounding(rule)
    assert not validate_rule_numeric_grounding(
        rule.model_copy(update={"value": 60.0})
    )
