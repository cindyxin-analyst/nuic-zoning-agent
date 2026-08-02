from __future__ import annotations

from datetime import datetime, timezone

from src.spatial.models import StreetGeometryResult
from src.spatial_source_registry import load_spatial_source_registry


def resolve_official_street_geometry() -> StreetGeometryResult:
    """Return registry-backed availability; never substitute non-official geometry."""
    records = load_spatial_source_registry()
    relevant = [
        item for item in records
        if item.source_id in {
            "jersey_city_official_street_centerlines",
            "jersey_city_official_row",
            "jersey_city_official_curb_lines",
        }
    ]
    available = [item for item in relevant if item.qa_status == "verified" and item.internal_url]
    if not available:
        return StreetGeometryResult(
            status="not_available",
            source_records=relevant,
            queried_at=datetime.now(timezone.utc),
            warnings=[
                "No approved official ROW/curb geometry is registered; frontage and numeric setback remain unresolved."
            ],
        )
    return StreetGeometryResult(
        status="partially_resolved",
        source_records=relevant,
        queried_at=datetime.now(timezone.utc),
        warnings=["Typed provider registration exists; runtime feature acquisition is pending layer approval."],
    )
