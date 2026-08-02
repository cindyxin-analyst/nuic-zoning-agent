from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from src.spatial.row_curb_provider import resolve_official_street_geometry
from src.spatial_source_registry import load_spatial_source_registry

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    records = load_spatial_source_registry()
    street = resolve_official_street_geometry()
    report = {
        "phase": "16.1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "implementation_status": "complete_fail_closed_pipeline",
        "data_qa_status": "pending",
        "fully_verified_geospatial_applicability": False,
        "projected_crs": "EPSG:3424",
        "distance_unit": "ft",
        "area_unit": "sqft",
        "map3_qa_status": next(item.qa_status for item in records if item.source_id == "journal_square_map_3"),
        "map5_qa_status": next(item.qa_status for item in records if item.source_id == "journal_square_map_5"),
        "official_street_geometry_status": street.status,
        "blocking_dependencies": [
            "reviewer-accepted distributed Map 3 control points and overlay review",
            "resolved Map 3 controlling applicability criterion",
            "reviewer-accepted Map 5 control points, segment and street-side review",
            "approved official ROW geometry",
            "approved official curb geometry",
        ],
        "safety_invariants": [
            "review_required plan maps cannot produce verified eligibility or setbacks",
            "Map 5 facade-to-curb width is never returned directly as property-line setback",
            "numeric distance operations require EPSG:3424",
            "unresolved bonus never replaces canonical base maximum",
            "unresolved frontage direction prevents approximate envelope insets",
        ],
    }
    output = ROOT / "artifacts" / "phase16_1_geospatial_verification.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    output.with_suffix(".md").write_text(
        "# Phase 16.1 Geospatial Verification\n\n"
        "**Implementation:** complete fail-closed pipeline  \n"
        "**Data QA:** pending  \n"
        "**Fully verified geospatial applicability:** No\n\n"
        + "\n".join(f"- {item}" for item in report["blocking_dependencies"]),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
