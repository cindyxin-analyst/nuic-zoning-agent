from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Any

from src.agent.orchestrator import resolve_property_zoning
from src.document_resolver import get_applicable_documents


def _record_to_dict(record: Any) -> dict[str, Any]:
    """
    Convert a Pydantic model, dataclass, or dictionary into a dictionary.
    """
    if isinstance(record, dict):
        return record.copy()

    if hasattr(record, "model_dump"):
        return record.model_dump()

    if is_dataclass(record):
        return asdict(record)

    if hasattr(record, "__dict__"):
        return vars(record).copy()

    raise TypeError(
        f"Unsupported record type: {type(record).__name__}"
    )


def _first_present(
    data: dict[str, Any],
    *field_names: str,
) -> Any:
    """
    Return the first available non-empty field.

    This allows the pipeline to tolerate slightly different
    Phase 4 schema names.
    """
    for field_name in field_names:
        value = data.get(field_name)

        if value not in (None, "", []):
            return value

    return None


def build_zoning_result(
    zoning_record: Any,
) -> dict[str, Any]:
    """
    Convert the Phase 4 ZoningRecord into the input format
    required by the Phase 5 Document Resolver.
    """
    zoning_data = _record_to_dict(zoning_record)

    redevelopment_plan = _first_present(
        zoning_data,
        "redevelopment_plan",
        "redevelopment_plan_name",
        "rdp_name",
    )

    base_zone = _first_present(
        zoning_data,
        "base_zone",
        "base_zoning",
        "zone",
    )

    zone_name = _first_present(
        zoning_data,
        "zone_name",
        "subdistrict",
        "redevelopment_zone",
    )

    overlays = _first_present(
        zoning_data,
        "overlays",
        "overlay_zones",
    )

    if overlays is None:
        overlays = []

    if isinstance(overlays, str):
        overlays = [overlays]

    if not isinstance(overlays, list):
        raise TypeError(
            "The Phase 4 overlays field must be a list, "
            "a string, or None."
        )

    if redevelopment_plan is None and base_zone is None:
        available_fields = sorted(zoning_data.keys())

        raise ValueError(
            "Could not find either redevelopment_plan or "
            "base_zone in the Phase 4 ZoningRecord. "
            f"Available fields: {available_fields}"
        )

    return {
        "redevelopment_plan": redevelopment_plan,
        "base_zone": base_zone,
        "overlays": overlays,
        "zone_name": zone_name,
    }


def run_zoning_pipeline(
    address: str,
) -> dict[str, Any]:
    """
    Run Phase 1 through Phase 5.

    Address
        -> PropertyRecord
        -> ZoningRecord
        -> Zoning result
        -> Applicable document package
    """
    if not address or not address.strip():
        raise ValueError("Address cannot be empty.")

    property_record, zoning_record = resolve_property_zoning(
        address.strip()
    )

    zoning_result = build_zoning_result(
        zoning_record
    )

    document_package = get_applicable_documents(
        redevelopment_plan=zoning_result.get(
            "redevelopment_plan"
        ),
        base_zone=zoning_result.get("base_zone"),
        overlays=zoning_result.get("overlays", []),
    )

    return {
        "property": _record_to_dict(property_record),
        "zoning_result": zoning_result,
        "document_package": document_package,
    }