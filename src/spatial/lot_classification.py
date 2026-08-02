from __future__ import annotations

from itertools import combinations

from shapely.geometry import shape

from src.schemas.property_rules import SourceCitation
from src.spatial.models import LotClassification, LotClassificationResult, ParcelFrontage, SpatialFeatureMatch


def classify_lot(
    *,
    frontages: list[ParcelFrontage],
    street_centerlines: list[SpatialFeatureMatch],
    controlling_definition: str,
    definition_source: SourceCitation,
    topology_tolerance_ft: float = 5.0,
) -> LotClassificationResult:
    verified = [item for item in frontages if item.adjacency_status == "verified" and item.street_name]
    streets = sorted({item.normalized_street_name or item.street_name for item in verified})
    if not controlling_definition.strip() or not verified:
        classification = LotClassification.UNRESOLVED
    elif len(streets) == 1:
        classification = LotClassification.INTERIOR
    elif len(streets) > 2:
        classification = LotClassification.MULTIPLE_FRONTAGE
    else:
        lines = {item.street_name: shape(item.geometry) for item in street_centerlines if item.street_name}
        intersects = bool(
            len(streets) == 2 and
            any(a.buffer(topology_tolerance_ft).intersects(b.buffer(topology_tolerance_ft))
                for a, b in combinations(lines.values(), 2))
        )
        classification = LotClassification.CORNER if intersects else LotClassification.THROUGH
    return LotClassificationResult(
        classification=classification,
        frontages=frontages,
        street_count=len(streets),
        controlling_definition=controlling_definition,
        definition_source=definition_source,
        classification_method="official ROW frontage plus official street topology",
        confidence="high" if classification is not LotClassification.UNRESOLVED else "low",
        warnings=[] if classification is not LotClassification.UNRESOLVED else ["Controlling definition or verified frontage geometry is unavailable."],
    )
