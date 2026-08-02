from __future__ import annotations

from typing import Any

from src.schemas.property import ZoningRecord
from src.schemas.regulatory_routing import (
    BaseZoningResult,
    RegulatoryRoute,
    RegulatoryRouteDecision,
)


def base_zoning_result_from_context(zoning: ZoningRecord) -> BaseZoningResult:
    embedded = getattr(zoning, "base_zoning_result", None)
    if embedded is not None:
        return embedded
    status = zoning.spatial_query_status.get("base_zoning")
    if status is None:
        status = "resolved" if zoning.base_zone else "unresolved"
    if status not in {
        "resolved", "split_zone", "not_separately_mapped",
        "no_intersection", "query_failed",
    }:
        status = "query_failed" if status == "query_failed" else "no_intersection"
    warning = next(
        (
            item for item in zoning.warnings
            if "base zoning" in item.casefold() or "zoning district" in item.casefold()
        ),
        None,
    )
    return BaseZoningResult(
        zone_code=zoning.base_zone,
        query_status=status,
        source_layer="Jersey City Zoning Districts Layer",
        warning=warning,
    )


def determine_regulatory_route(
    zoning_context: ZoningRecord | dict[str, Any],
) -> RegulatoryRouteDecision:
    zoning = (
        zoning_context
        if isinstance(zoning_context, ZoningRecord)
        else ZoningRecord.model_validate(zoning_context)
    )
    base = base_zoning_result_from_context(zoning)
    rdp_status = zoning.spatial_query_status.get("redevelopment_plan")
    if rdp_status is None:
        rdp_status = "resolved" if zoning.redevelopment_plan else "unresolved"

    if zoning.redevelopment_plan and rdp_status == "resolved":
        return RegulatoryRouteDecision(
            route_type=RegulatoryRoute.REDEVELOPMENT_PLAN,
            reason="An active controlling redevelopment plan was resolved.",
            base_zoning=base,
            redevelopment_query_status="resolved",
            controlling_redevelopment_plan=zoning.redevelopment_plan,
            controlling_subdistrict=zoning.subdistrict,
        )
    if rdp_status == "not_detected" and base.query_status in {"resolved", "split_zone"}:
        return RegulatoryRouteDecision(
            route_type=RegulatoryRoute.BASE_ZONING_LDO,
            reason="The redevelopment layer was queried successfully with no applicable plan; the base district controls.",
            base_zoning=base,
            redevelopment_query_status="not_detected",
        )
    return RegulatoryRouteDecision(
        route_type=RegulatoryRoute.UNRESOLVED,
        reason=(
            "The controlling regulatory route is unresolved: the redevelopment-plan "
            f"query status is {rdp_status!r} and the base-zoning status is "
            f"{base.query_status!r}. A failed or unknown RDP query is not evidence "
            "that no redevelopment plan applies."
        ),
        base_zoning=base,
        redevelopment_query_status=(
            rdp_status if rdp_status in {"resolved", "not_detected", "query_failed"} else "unresolved"
        ),
    )
