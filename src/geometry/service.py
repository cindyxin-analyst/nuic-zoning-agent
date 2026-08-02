from __future__ import annotations
from copy import deepcopy
from uuid import uuid4
from src.geometry.envelope import calculate_buildable_envelope
from src.geometry.massing import build_preliminary_massing
from src.geometry.parcel import analyze_parcel_geometry

class GeometryRepository:
    def __init__(self): self._records: dict[str, dict] = {}
    def save(self, record: dict) -> str:
        identifier = record.get("analysis_id") or uuid4().hex
        self._records[identifier] = deepcopy({**record, "analysis_id": identifier})
        return identifier
    def get(self, identifier: str) -> dict | None:
        value = self._records.get(identifier)
        return deepcopy(value) if value else None

DEFAULT_GEOMETRY_REPOSITORY = GeometryRepository()

def analyze_geometry(*, property_context: dict, verified_zoning_rules: dict, parcel_geometry: dict, source_crs: str, street_adjacencies: list[dict], scenario: dict, geometry_assumptions: dict | None = None, environmental_constraints: dict | None = None, repository: GeometryRepository = DEFAULT_GEOMETRY_REPOSITORY) -> dict:
    parcel_analysis, validated = analyze_parcel_geometry(parcel_geometry, source_crs=source_crs, street_adjacencies=street_adjacencies, geometry_source=property_context.get("geometry_source"))
    envelope = calculate_buildable_envelope({**property_context, "parcel_geometry": validated.geometry}, verified_zoning_rules, parcel_analysis, scenario, geometry_assumptions, environmental_constraints)
    massing = build_preliminary_massing(envelope, floor_to_floor_height_ft=(geometry_assumptions or {}).get("floor_to_floor_height_ft", 10))
    record = {"parcel_geometry_analysis": parcel_analysis, "buildable_envelope": envelope, "preliminary_massing": massing}
    record["analysis_id"] = repository.save(record)
    return record
