from __future__ import annotations

from datetime import date
from typing import Any

from src.schemas.source_manager import CheckStatus, ReviewStatus, SourceStatus


def production_eligible(record: dict[str, Any], registry: dict[str, Any], *, on_date: date | None = None) -> bool:
    """Fail closed for managed sources while preserving active legacy records."""
    if "activation_status" not in record:
        return record.get("status") == "active" and record.get("legal_status") not in {"superseded", "inactive"}
    if record.get("activation_status") != SourceStatus.ACTIVE.value:
        return False
    required = {
        "validation_status": CheckStatus.PASSED.value,
        "test_status": CheckStatus.PASSED.value,
        "golden_case_status": CheckStatus.PASSED.value,
        "test_index_status": CheckStatus.PASSED.value,
    }
    if any(record.get(field) != expected for field, expected in required.items()):
        return False
    document_id = record.get("document_id")
    if document_id not in registry.get("source_manager", {}).get("production_index", {}).get("document_ids", []):
        return False
    if record.get("activation_mode") == "provisional_supplemental":
        return record.get("automated_test_status") == CheckStatus.PASSED.value
    today = on_date or date.today()
    try:
        effective = date.fromisoformat(record["effective_date"])
        valid_through = date.fromisoformat(record["valid_through"]) if record.get("valid_through") else None
    except (KeyError, TypeError, ValueError):
        return False
    if effective > today or (valid_through and valid_through < today):
        return False
    return bool(
        record.get("applicable_zones") or record.get("applicable_overlays")
        or record.get("applicable_redevelopment_areas") or record.get("applicable_parcels")
        or record.get("document_type") in {"land_development_ordinance", "municipal_code_webpage"}
    )
