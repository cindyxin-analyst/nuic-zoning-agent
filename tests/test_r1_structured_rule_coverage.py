from src.services.development_analysis_service import (
    _base_zone_structured_assertions,
    build_development_analysis,
)
from src.schemas.property import ZoningRecord
from tests.phase16_helpers import base_resolution, property_record, validation


def _by_field(*, area=2500):
    assertions = _base_zone_structured_assertions("R-1", lot_area_sqft=area)
    return {item.field_name: item for item in assertions}


def test_r1_density_and_non_numeric_controls_keep_source_lineage():
    fields = _by_field()
    assert fields["density_units_per_acre"].canonical_value == 42
    assert fields["density_control_method"].canonical_value["regulated_by_far"] is False
    for name in (
        "density_units_per_acre", "front_setback_control_method",
        "rear_setback_control_method", "parking_rules", "open_space_control_method",
        "building_type",
    ):
        assertion = fields[name]
        assert assertion.source_document_id == "jersey_city_ldo"
        assert assertion.source_section_id == "CH345ZO_ARTVZODEST_S345-41NEHODI"
        assert assertion.metadata["chunk_id"].startswith("jersey_city_ldo:")
        assert assertion.metadata["currency_status"] == "unresolved"
        assert assertion.metadata["reconciliation_complete"] is False


def test_r1_conditional_rules_do_not_invent_setback_or_parking_numbers():
    fields = _by_field(area=None)
    assert "adjacent building line" in fields["front_setback_control_method"].canonical_value
    assert "25% or 30%" in fields["rear_setback_control_method"].canonical_value
    assert "Verified lot depth" in fields["rear_setback_control_method"].metadata["conditions"]
    assert "Unit and bedroom count" in fields["parking_rules"].metadata["conditions"]
    assert "No separate district-wide" in fields["open_space_control_method"].canonical_value


def test_r1_building_type_is_form_not_permitted_use():
    building = _by_field()["building_type"]
    assert "Detached, semi-detached, attached/zero-lot-line" in building.canonical_value
    assert "Residential" != building.canonical_value


def test_phase16_consumes_r1_density_and_semantic_controls():
    analysis = build_development_analysis(
        address="1 Test Street, Jersey City, NJ",
        property_record=property_record(area=2500),
        zoning_record=ZoningRecord(base_zone="R-1"),
        applicable_documents=base_resolution(),
        validation_result=validation(lot_verified=True),
        include_indexed_base_zone_assertions=True,
    )
    standards = {item.category: item for item in analysis.development_standards}
    assert standards["density"].value == 42
    assert standards["floor_area_ratio"].display_status == "not_regulated"
    assert standards["open_space"].display_status == "not_regulated"
    assert standards["front_setback"].display_status == "verified_conditional"
    assert standards["rear_setback"].display_status == "verified_conditional"
    assert "0.3 spaces per bedroom" in str(standards["parking"].value)
    assert "attached/zero-lot-line" in standards["building_type"].value
