from src.services.development_analysis_service import build_development_analysis
from tests.phase16_helpers import assertion, property_record, rdp_resolution, rdp_zoning, validation


def _area_assertion(field, value, area, page):
    return assertion(
        field,
        value,
        "jackson_hill_rdp",
        f"{area} standards",
        page,
        metadata={"land_use_area": area},
    )


def test_selected_residential_area_excludes_mixed_use_calculation_inputs():
    result = build_development_analysis(
        address="x",
        property_record=property_record(),
        zoning_record=rdp_zoning(subdistrict="Residential"),
        applicable_documents=rdp_resolution(),
        validation_result=validation(
            _area_assertion("max_stories", 15, "Residential", 9),
            _area_assertion("max_lot_coverage_pct", 40.0, "Residential", 9),
            _area_assertion("max_stories", 12, "Mixed Use Areas", 10),
            _area_assertion("max_lot_coverage_pct", 80.0, "Mixed Use Areas", 10),
        ),
    )
    assert result.land_use_area_resolution == "resolved"
    assert result.selected_land_use_area == "Residential"
    assert result.calculations["maximum_footprint"].value == 2000
    assert result.calculations["gross_envelope"].value == 30000
    assert all(
        item.land_use_area in {None, "Residential"}
        for item in result.development_standards
        if item.value is not None
    )


def test_unresolved_multiple_areas_fail_closed_without_area_calculations():
    result = build_development_analysis(
        address="x",
        property_record=property_record(),
        zoning_record=rdp_zoning(),
        applicable_documents=rdp_resolution(),
        validation_result=validation(
            _area_assertion("max_stories", 15, "Residential", 9),
            _area_assertion("max_lot_coverage_pct", 40.0, "Residential", 9),
            _area_assertion("max_stories", 12, "Mixed Use Areas", 10),
            _area_assertion("max_lot_coverage_pct", 80.0, "Mixed Use Areas", 10),
        ),
    )
    assert result.land_use_area_resolution == "multiple_candidates"
    assert result.selected_land_use_area is None
    assert len(result.land_use_areas_found) == 2
    assert {item.applicability for item in result.land_use_areas_found} == {"candidate"}
    assert result.calculations["maximum_footprint"].value is None
    assert result.calculations["gross_envelope"].value is None
    assert result.calculations["estimated_unit_capacity"].value is None
    assert result.overall_confidence == "low"
    assert result.analysis_status in {"partial", "blocked"}
    assert any("land-use/reuse area" in item for item in result.missing_information)
