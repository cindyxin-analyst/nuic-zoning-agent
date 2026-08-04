"""Canonical projection of parcel facts, regulatory standards, and derived outputs."""

from __future__ import annotations

from typing import Any

from src.schemas.current_property import CurrentPropertyState


STANDARD_LABELS = {
    "maximum_stories": "Maximum stories",
    "maximum_height": "Maximum height",
    "maximum_lot_coverage": "Maximum coverage",
    "front_setback": "Front setback",
    "rear_setback": "Rear setback",
    "side_setbacks": "Side setbacks",
    "minimum_lot_area": "Minimum lot area",
    "minimum_lot_width": "Minimum lot width",
    "minimum_lot_depth": "Minimum lot depth",
    "parking": "Parking rule",
    "density": "Density",
    "floor_area_ratio": "FAR",
    "open_space": "Open space",
    "building_type": "Building form",
}


def build_verified_derived_facts(state: CurrentPropertyState) -> dict[str, Any]:
    analysis = state.development_analysis or {}
    summary = analysis.get("property_summary") or {}
    analysis_address = str(summary.get("normalized_address") or state.normalized_address)
    if _address_key(analysis_address) != _address_key(state.normalized_address):
        raise ValueError("PROPERTY_ANALYSIS_ADDRESS_MISMATCH")

    parcel = state.parcel_context
    parcel_facts = [
        _fact("Parcel area", parcel.get("lot_area_sqft") or parcel.get("area_sqft"), "verified_numeric", "sq ft"),
        _fact("Actual lot width", parcel.get("lot_width_ft"), "verified_numeric", "ft", missing="Not verified"),
        _fact("Actual lot depth", parcel.get("lot_depth_ft"), "verified_numeric", "ft", missing="Not verified"),
        _fact("Block", parcel.get("block"), "verified_text"),
        _fact("Lot", parcel.get("lot"), "verified_text"),
        _fact("Base zoning", " ".join(filter(None, (state.base_zoning.get("zone"), state.base_zoning.get("name")))), "verified_text"),
    ]

    standards = []
    for finding in analysis.get("development_standards") or []:
        category = finding.get("category")
        if category not in STANDARD_LABELS:
            continue
        display = finding.get("display_status") or finding.get("status") or "unresolved"
        value = finding.get("value")
        if display == "verified_conditional" and value is None:
            value = "Rule verified; parcel-specific tier unresolved"
        elif display in {"not_regulated", "not_separately_regulated"}:
            value = finding.get("finding") or "Not separately regulated"
        else:
            value = value if value is not None else finding.get("finding")
        standards.append(_fact(
            STANDARD_LABELS[category], value,
            "verified_conditional" if display == "verified_conditional" else
            "not_separately_regulated" if display in {"not_regulated", "not_separately_regulated"} else
            "verified_numeric" if isinstance(value, (int, float)) else "verified_text",
            finding.get("unit"),
        ))

    options = analysis.get("development_options") or {}
    option = options.get("maximum_by_right") or options.get("conservative") or {}
    option_address = options.get("normalized_address")
    if option_address and _address_key(option_address) != _address_key(state.normalized_address):
        raise ValueError("PROPERTY_OPTIONS_ADDRESS_MISMATCH")
    representative = option.get("representative_result") or {}
    calculations = representative.get("calculations") or {}
    approval = analysis.get("approval_path") or {}
    derived = [
        _derived("Buildable footprint", calculations.get("buildable_footprint"), "sq ft", option.get("footprint_range_sqft")),
        _derived("Gross floor area", calculations.get("gross_floor_area"), "sq ft", option.get("gross_floor_area_range_sqft")),
        _derived("Net residential area", calculations.get("net_residential_area"), "sq ft", option.get("net_residential_area_range_sqft")),
        _derived("Estimated units", calculations.get("estimated_units"), "units", option.get("unit_range")),
        _derived("Required parking", calculations.get("required_parking"), "spaces", option.get("parking_range")),
        _fact("Current approval path", approval.get("project_path_type"), "derived", missing="Requires project details"),
    ]
    return {
        "normalized_address": state.normalized_address,
        "analysis_id": state.property_fingerprint,
        "context_version": state.property_fingerprint,
        "verified_parcel_facts": parcel_facts,
        "regulatory_standards": standards,
        "derived_outputs": derived,
    }


def _derived(label: str, calculation: Any, units: str, fallback_range=None) -> dict[str, Any]:
    calculation = calculation or {}
    value = calculation.get("value")
    if value is None and fallback_range:
        value = "–".join(str(item) for item in fallback_range)
    status = calculation.get("status") or "missing_input"
    return _fact(label, value, "derived" if value is not None else status, units, missing="Not calculable")


def _fact(label, value, status, units=None, *, missing="Not provided"):
    if value in (None, "") and status in {"verified_numeric", "verified_text"}:
        status = "missing_input"
    return {"label": label, "value": value, "display": missing if value in (None, "") else str(value), "status": status, "units": units}


def _address_key(value: str) -> str:
    return " ".join(str(value).casefold().replace(",", " ").split())
