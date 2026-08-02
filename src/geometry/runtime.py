from __future__ import annotations
from hashlib import sha256
import json

FAILURE_REASONS = frozenset({
    "INVALID_PARCEL_GEOMETRY", "FRONTAGE_NOT_DETERMINABLE", "RULE_MISSING",
    "RULE_CONFLICT", "SOURCE_UNAVAILABLE", "TOPOGRAPHIC_SURVEY_REQUIRED",
    "RESPONSE_LIMIT_EXCEEDED",
})

def geometry_cache_key(parcel_hash: str, rules: dict, scenario: dict, assumptions: dict) -> str:
    payload = json.dumps([parcel_hash, rules, scenario, assumptions], sort_keys=True, default=str, separators=(",", ":"))
    return sha256(payload.encode()).hexdigest()

def topography_cache_key(parcel_hash: str, source_id: str, spacing_ft: float) -> str:
    return sha256(f"{parcel_hash}|{source_id}|{spacing_ft}".encode()).hexdigest()
