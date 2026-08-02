from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.external_sources.registry import get_registered_gis_source
from src.schemas.environmental import EnvironmentalSourceCitation


def feature_geometry(feature: dict[str, Any]) -> dict[str, Any] | None:
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict): return None
    if "type" in geometry: return geometry
    if "rings" in geometry: return {"type": "Polygon", "coordinates": geometry["rings"]}
    if "x" in geometry and "y" in geometry:
        return {"type": "Point", "coordinates": [geometry["x"], geometry["y"]]}
    return None


def attributes(feature: dict[str, Any]) -> dict[str, Any]:
    value = feature.get("attributes", {})
    return value if isinstance(value, dict) else {}


def citation(source_id: str, *, feature_id: str | None, finding: str,
             query_type: str = "polygon_intersection") -> EnvironmentalSourceCitation:
    source = get_registered_gis_source(source_id)
    return EnvironmentalSourceCitation(
        source_id=source.source_id, document_id=f"{source.source_id}:{source.layer_id}",
        source_title=source.source_name, source_type="arcgis",
        excerpt=finding, retrieved_at=datetime.now(timezone.utc),
        agency=source.agency, layer_name=source.layer_name,
        feature_id=feature_id, valid_as_of=str(source.valid_as_of) if source.valid_as_of else None,
        query_type=query_type,
    )
