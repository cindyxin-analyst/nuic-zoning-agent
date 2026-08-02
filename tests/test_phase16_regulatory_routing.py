from src.regulatory_routing import determine_regulatory_route
from src.schemas.property import ZoningRecord
from src.schemas.regulatory_routing import RegulatoryRoute


def test_active_redevelopment_plan_controls_without_erasing_base_zone():
    decision = determine_regulatory_route(
        ZoningRecord(
            base_zone="R-1",
            redevelopment_plan="Current Consolidated Plan",
            subdistrict="Zone 3",
            spatial_query_status={
                "base_zoning": "resolved",
                "redevelopment_plan": "resolved",
            },
        )
    )
    assert decision.route_type is RegulatoryRoute.REDEVELOPMENT_PLAN
    assert decision.base_zoning.zone_code == "R-1"


def test_successful_no_rdp_query_routes_to_ldo():
    decision = determine_regulatory_route(
        ZoningRecord(
            base_zone="R-1",
            spatial_query_status={
                "base_zoning": "resolved",
                "redevelopment_plan": "not_detected",
            },
        )
    )
    assert decision.route_type is RegulatoryRoute.BASE_ZONING_LDO


def test_failed_rdp_query_never_falls_through_to_ldo():
    decision = determine_regulatory_route(
        ZoningRecord(
            base_zone="R-1",
            spatial_query_status={
                "base_zoning": "resolved",
                "redevelopment_plan": "query_failed",
            },
        )
    )
    assert decision.route_type is RegulatoryRoute.UNRESOLVED
    assert "not evidence" in decision.reason
