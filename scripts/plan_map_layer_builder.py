from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKSUM = "45e129379d9269945ac875260f47e2274169fd7222b715c410929bc2064e4372"


def build(map_number: int, title: str, page: int, geometry_type: str) -> None:
    target = ROOT / "data" / "plan_maps" / "journal_square"
    target.mkdir(parents=True, exist_ok=True)
    stem = "map_3_corner_bonus" if map_number == 3 else "map_5_sidewalk_segments"
    geojson = {
        "type": "FeatureCollection",
        "name": stem,
        "crs": {"type": "name", "properties": {"name": "EPSG:3424"}},
        "features": [],
    }
    (target / f"{stem}.geojson").write_text(json.dumps(geojson, indent=2), encoding="utf-8")
    controls = {
        "map_number": map_number,
        "control_points": [],
        "transform_model": None,
        "status": "unresolved",
        "warning": "No reviewer-accepted official control points are available.",
    }
    (target / f"map_{map_number}_control_points.json").write_text(json.dumps(controls, indent=2), encoding="utf-8")
    metadata = {
        "schema_version": "1.0",
        "controlling_document_id": "journal_square_2060_rdp",
        "map_number": map_number,
        "map_title": title,
        "official_pdf_page": page,
        "document_checksum": CHECKSUM,
        "geometry_type": geometry_type,
        "target_crs": "EPSG:3424",
        "georeferencing_method": "pending_control_point_transform",
        "derivation_method": "official PDF vector inspection; no production features published",
        "qa_status": "review_required",
        "criterion_status": "unresolved" if map_number == 3 else "text_identified_geometry_pending",
        "reviewer": None,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_citations": [{"document_id": "journal_square_2060_rdp", "page_number": page}],
    }
    (target / f"map_{map_number}_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
