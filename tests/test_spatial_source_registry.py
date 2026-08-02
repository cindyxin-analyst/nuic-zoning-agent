from src.spatial_source_registry import load_spatial_source_registry


def test_required_official_and_plan_map_sources_are_registered():
    records = {item.source_id: item for item in load_spatial_source_registry()}
    assert {"jersey_city_parcels_2024", "jersey_city_official_row", "jersey_city_official_curb_lines", "journal_square_map_3", "journal_square_map_5"} <= records.keys()
    assert records["jersey_city_official_curb_lines"].qa_status == "unavailable"
    assert records["journal_square_map_3"].qa_status == "review_required"
