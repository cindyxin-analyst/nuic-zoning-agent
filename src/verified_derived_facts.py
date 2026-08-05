"""Nine canonical property facts projected from the current analysis snapshot."""

from __future__ import annotations

from typing import Any

from src.schemas.current_property import CurrentPropertyState
from src.schemas.development_scenario import DevelopmentScenarioInputs


FACT_LABELS = (
    "Parcel area", "Zoning", "Buildable footprint", "Lot width",
    "Maximum stories", "Current GFA", "Lot depth", "Maximum height",
    "Current approval path",
)


def build_verified_derived_property_facts(
    state: CurrentPropertyState,
) -> list[dict[str, Any]]:
    """Return the only user-visible facts projection; never parse UI strings."""
    analysis = state.development_analysis or {}
    summary = analysis.get("property_summary") or {}
    analysis_address = str(summary.get("normalized_address") or state.normalized_address)
    if _address_key(analysis_address) != _address_key(state.normalized_address):
        raise ValueError("PROPERTY_ANALYSIS_ADDRESS_MISMATCH")

    inputs = (
        DevelopmentScenarioInputs.model_validate(analysis["scenario_inputs"])
        if analysis.get("scenario_inputs") else None
    )
    parcel = state.parcel_context
    options = analysis.get("development_options") or {}
    option_address = options.get("normalized_address")
    if option_address and _address_key(option_address) != _address_key(state.normalized_address):
        raise ValueError("PROPERTY_OPTIONS_ADDRESS_MISMATCH")
    selected_id = options.get("selected_option_id") or "maximum_by_right"
    selected = options.get(selected_id) or options.get("maximum_by_right") or options.get("conservative") or {}
    result = selected.get("representative_result") or {}
    calculations = result.get("calculations") or {}

    area = inputs.parcel.lot_area_sqft if inputs else None
    width = inputs.parcel.lot_width_ft if inputs else None
    depth = inputs.parcel.lot_depth_ft if inputs else None
    current_gfa = inputs.parcel.current_building_gfa_sqft if inputs else None
    stories = inputs.rules.max_stories if inputs else None
    height = inputs.rules.max_height_ft if inputs else None
    zone_parts = [
        state.base_zoning.get("zone"), state.base_zoning.get("name"),
        state.redevelopment_plan.get("plan"), state.redevelopment_plan.get("subdistrict"),
    ]
    zoning = " · ".join(dict.fromkeys(str(v) for v in zone_parts if v))
    approval = analysis.get("approval_path") or analysis.get("approval_paths") or {}
    canonical = analysis.get("canonical_standards") or {}
    standards = {
        item.get("category"): item
        for item in analysis.get("development_standards") or []
    }
    story_fallback = canonical.get("max_stories") or (standards.get("maximum_stories") or {}).get("value")
    height_fallback = canonical.get("max_height_ft") or (standards.get("maximum_height") or {}).get("value")
    approval_value = (
        result.get("approval_path_type")
        or approval.get("project_path_type")
        or approval.get("path_type")
    )
    footprint = calculations.get("buildable_footprint") or {}
    footprint_value = footprint.get("value")
    if footprint_value is None and selected.get("footprint_range_sqft"):
        footprint_value = _range(selected["footprint_range_sqft"])

    facts = [
        _input_fact("Parcel area", area, "sq ft", fallback=parcel.get("lot_area_sqft") or parcel.get("area_sqft")),
        _fact("Zoning", zoning or None, "verified_text"),
        _fact("Buildable footprint", footprint_value, "derived" if footprint_value is not None else "missing_input", "sq ft", "Not calculable"),
        _input_fact("Lot width", width, "ft", fallback=parcel.get("lot_width_ft"), missing="Not available from current parcel data"),
        _input_fact("Maximum stories", stories, "stories", fallback=story_fallback, conditional=True),
        _input_fact("Current GFA", current_gfa, "sq ft", fallback=parcel.get("current_building_gfa_sqft") or parcel.get("current_gfa_sqft"), missing="Not available from current official sources"),
        _input_fact("Lot depth", depth, "ft", fallback=parcel.get("lot_depth_ft"), missing="Not available from current parcel data"),
        _input_fact("Maximum height", height, "ft", fallback=height_fallback, conditional=True),
        _fact("Current approval path", approval_value, "derived", missing="Requires project details"),
    ]
    assert tuple(item["label"] for item in facts) == FACT_LABELS
    return facts


def build_verified_derived_facts(state: CurrentPropertyState) -> dict[str, Any]:
    """Backward-compatible wrapper for non-UI callers."""
    return {
        "normalized_address": state.normalized_address,
        "analysis_id": state.property_fingerprint,
        "context_version": state.property_fingerprint,
        "property_facts": build_verified_derived_property_facts(state),
    }


def _input_fact(label, item, units, *, fallback=None, conditional=False, missing="Not verified"):
    value = item.value if item and item.value is not None else fallback
    status = item.status.value if item else "missing_input"
    if value is not None:
        status = "verified_numeric" if status == "verified" else status
    elif conditional and item and item.note:
        value = f"Conditional · {item.note}"
        status = "conditional"
    return _fact(label, value, status, units, missing)


def _fact(label, value, status, units=None, missing="Not provided"):
    return {
        "label": label, "value": value,
        "display": missing if value in (None, "") else str(value),
        "status": status, "units": units,
    }


def _range(values) -> str:
    return "–".join(str(value) for value in values)


def _address_key(value: str) -> str:
    return " ".join(str(value).casefold().replace(",", " ").split())
