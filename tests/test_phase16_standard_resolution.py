from src.services.development_analysis_service import build_development_analysis
from src.tiered_development_standards import extract_density_control_rule
from tests.phase16_helpers import assertion, property_record, rdp_resolution, rdp_zoning, validation
from tests.tiered_height_helpers import tables


def _tier_assertion(*, transit=None):
    standard, transit_table = tables()
    return assertion(
        "tiered_building_height",
        {
            "standard_table": standard.model_dump(mode="json"),
            "transit_table": transit_table.model_dump(mode="json"),
        },
        "jackson_hill_rdp",
        "Density and Height Requirements",
        14,
        metadata={
            "within_hblr_1000_ft": transit,
            "table_number": "1.1 / 1.2",
            "raw_excerpt": standard.tiers[1].raw_excerpt,
            "normalized_table_excerpt": standard.tiers[1].normalized_table_excerpt,
            "supports": ["maximum_stories", "maximum_height", "minimum_height"],
        },
    )


def _density_assertion():
    rule = extract_density_control_rule(
        "Density is not regulated by floor area ratio or units per acre in this zone. "
        'Instead, a "building envelope" is defined depending on the size and shape of the site.',
        source_id="density",
        zone_name="Zone 1",
    )
    return assertion(
        "density_control_method",
        rule.model_dump(mode="json"),
        "jackson_hill_rdp",
        "Density and Height Requirements",
        14,
        metadata={
            "supporting_text": rule.finding,
            "supports": ["density", "floor_area_ratio"],
        },
    )


def _build(*, transit=None, area=4592.0, include_coverage=False):
    assertions = [_tier_assertion(transit=transit), _density_assertion()]
    if include_coverage:
        assertions.append(
            assertion(
                "max_lot_coverage_pct", 60.0, "jackson_hill_rdp", "Coverage", 20
            )
        )
    return build_development_analysis(
        address="Generic address",
        property_record=property_record(area=area),
        zoning_record=rdp_zoning(),
        applicable_documents=rdp_resolution(),
        validation_result=validation(*assertions, lot_verified=area is not None),
    )


def test_verified_tier_and_density_map_to_detailed_findings_independently():
    result = _build(transit=None)
    by_category = {item.category: item for item in result.development_standards}
    assert by_category["maximum_stories"].value == 5
    assert by_category["maximum_height"].value == 55
    assert by_category["minimum_building_height"].value == 3
    assert by_category["maximum_stories"].display_status == "verified_conditional"
    assert "potentially 6 stories" in by_category["maximum_stories"].finding
    assert "potentially 65 feet" in by_category["maximum_height"].finding
    assert by_category["density"].display_status == "not_regulated"
    assert by_category["floor_area_ratio"].display_status == "not_regulated"
    assert "not regulated through FAR" in by_category["density"].finding
    assert by_category["maximum_lot_coverage"].display_status == "not_regulated"
    assert "No separate numerical percentage cap" in by_category["maximum_lot_coverage"].finding
    assert by_category["maximum_stories"].confidence == "high"
    assert result.overall_confidence in {"low", "medium", "high"}


def test_missing_coverage_does_not_hide_height_but_prevents_envelope():
    result = _build(transit=False)
    by_category = {item.category: item for item in result.development_standards}
    assert by_category["maximum_stories"].value == 5
    assert by_category["maximum_height"].value == 55
    assert result.calculations["maximum_footprint"].status == "requires_review"
    assert result.envelope_control_mode.value in {
        "geometry_and_setbacks", "non_numeric_regulatory_envelope"
    }
    assert result.calculations["gross_envelope"].status == "requires_review"


def test_verified_transit_uses_transit_scenario_without_mixing_standard_values():
    result = _build(transit=True)
    by_category = {item.category: item for item in result.development_standards}
    assert by_category["maximum_stories"].value == 6
    assert by_category["maximum_height"].value == 65


def test_lot_area_missing_keeps_rule_and_full_table_visible():
    result = _build(area=None)
    by_category = {item.category: item for item in result.development_standards}
    stories = by_category["maximum_stories"]
    assert stories.rule_verified
    assert not stories.parcel_application_verified
    assert stories.value is None
    assert stories.display_status == "verified_conditional"
    assert any("Lot Area:" in item for item in stories.notes)
    assert result.calculations["gross_envelope"].status == "not_calculable"


def test_table_source_contains_page_row_table_number_and_official_url():
    result = _build(transit=False)
    stories = next(
        item for item in result.development_standards
        if item.category == "maximum_stories"
    )
    source = next(item for item in result.sources if item.source_id in stories.source_ids)
    assert source.document == "Jackson Hill Redevelopment Plan"
    assert source.section == "Density and Height Requirements"
    assert source.table_number == "1.1 / 1.2"
    assert source.page == 14
    assert "4,000 to 8,999" in source.raw_excerpt
    assert source.normalized_table_excerpt
    assert source.official_url == "https://data.jerseycitynj.gov/jackson-hill"
