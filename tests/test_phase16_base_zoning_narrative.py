from src.base_zoning_narrative import compose_base_zoning_analysis
from src.schemas.property import PropertyRecord, ZoningRecord


def test_r1_uses_municode_narrative_and_full_supporting_text():
    response = compose_base_zoning_analysis(
        address="285 Liberty Ave",
        question="What can I build here?",
        property_record=PropertyRecord(
            normalized_address="285 Liberty Ave, Jersey City, NJ",
            parcel_geometry={"rings": []},
            source_name="fixture",
        ),
        zoning_record=ZoningRecord(
            base_zone="R-1",
            spatial_query_status={
                "base_zoning": "resolved",
                "redevelopment_plan": "not_detected",
                "historic": "not_detected",
                "overlay": "not_detected",
            },
        ),
    )
    payload = response.model_dump(mode="json")
    assert response.route_type == "base_zoning_ldo"
    assert response.supporting_sources[0].full_applicable_text
    assert len(response.supporting_sources[0].full_applicable_text) > 1000
    serialized = str(payload)
    assert "official_url" not in serialized
    assert "Preliminary Development Analysis" not in response.analysis
    assert "No verified standard found" not in response.analysis
