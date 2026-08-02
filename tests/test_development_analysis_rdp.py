from src.services.development_analysis_service import build_development_analysis
from tests.phase16_helpers import (
    assertion,
    property_record,
    rdp_resolution,
    rdp_zoning,
    validation,
)


def test_rdp_dimensional_rules_override_base_zoning_rules():
    result = build_development_analysis(
        address="1 Test Street",
        property_record=property_record(),
        zoning_record=rdp_zoning(),
        applicable_documents=rdp_resolution(),
        validation_result=validation(
            assertion("max_stories", 3, "jersey_city_ldo", "§345-40"),
            assertion("max_lot_coverage_pct", 50.0, "jersey_city_ldo", "§345-40"),
            assertion("max_stories", 5, "jackson_hill_rdp", "Zone 1 Bulk", 22),
            assertion("max_lot_coverage_pct", 70.0, "jackson_hill_rdp", "Zone 1 Bulk", 22),
        ),
    )
    assert result.applicable_zoning.redevelopment_plan.name == "Jackson Hill Redevelopment Plan"
    assert result.applicable_zoning.subdistrict == "Zone 1"
    assert result.calculations["maximum_footprint"].value == 3500
    assert result.calculations["gross_envelope"].value == 17500
    numerical_sources = {
        finding.source_document
        for finding in result.development_standards
        if finding.value is not None
    }
    assert numerical_sources == {"Jackson Hill Redevelopment Plan"}


def test_verified_amendment_overrides_old_plan_value():
    result = build_development_analysis(
        address="1 Test Street",
        property_record=property_record(),
        zoning_record=rdp_zoning(),
        applicable_documents=rdp_resolution(include_amendment=True),
        validation_result=validation(
            assertion("max_stories", 5, "jackson_hill_rdp", "Old Bulk", 22),
            assertion("max_stories", 7, "jackson_hill_verified_amendment", "Amended Bulk", 4),
            assertion("max_lot_coverage_pct", 70.0, "jackson_hill_rdp", "Zone 1 Bulk", 22),
        ),
    )
    stories = next(item for item in result.development_standards if item.category == "maximum_stories")
    assert stories.value == 7
    assert stories.source_document == "Jackson Hill Verified Amendment"
    assert stories.page == 4
    assert stories.official_url == "https://data.jerseycitynj.gov/jackson-hill-amendment"
    assert result.calculations["gross_envelope"].value == 24500
