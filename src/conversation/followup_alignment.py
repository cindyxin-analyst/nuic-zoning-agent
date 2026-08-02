from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
from typing import Any

from src.schemas.conversation import NumericRange

FOLLOWUP_ANALYSIS_STALE = "FOLLOWUP_ANALYSIS_STALE"


def normalize_numeric_range(
    value: Any,
    *,
    unit: str,
    basis: str,
) -> NumericRange | None:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    minimum, maximum = value
    if minimum is None or maximum is None:
        return None
    try:
        low, high = Decimal(str(minimum)), Decimal(str(maximum))
    except Exception:
        return None
    if low > high:
        return None
    return NumericRange(
        minimum=low,
        maximum=high,
        unit=unit,
        basis=basis,
        status="Calculated Range",
    )


def format_numeric_range(value: Any, *, unit: str, basis: str) -> str:
    normalized = normalize_numeric_range(value, unit=unit, basis=basis)
    if normalized is None:
        return "Not currently calculable"
    low = f"{normalized.minimum:g}"
    high = f"{normalized.maximum:g}"
    if low == high:
        return f"Approximately {low} {unit} under {basis}"
    return f"Approximately {low}–{high} {unit} under {basis}"


def rebuild_current_development_analysis(state) -> dict[str, Any]:
    """Rebuild only from saved state; performs no retrieval or ingestion."""
    return {
        "analysis_title": "Preliminary Development Analysis",
        "property_summary": deepcopy(state.property_context),
        "applicable_zoning": deepcopy(state.zoning_context),
        "development_standards": list(deepcopy(state.verified_rules).values()),
        "development_options": deepcopy(state.current_scenarios),
        "approval_path": deepcopy(state.current_approval_paths),
        "financial_results": deepcopy(state.current_financial_results),
        "sources": deepcopy(state.calculation_registry.get("supporting_sources") or []),
        "scenario_version_id": state.current_version_id,
    }


def ensure_current_development_analysis(state) -> dict[str, Any]:
    if not state.current_development_analysis:
        state.current_development_analysis = rebuild_current_development_analysis(state)
    return state.current_development_analysis


def validate_followup_analysis_consistency(
    current_development_analysis: dict[str, Any],
    followup_answer_data: dict[str, Any],
) -> list[str]:
    mismatches: list[str] = []
    main_property = current_development_analysis.get("property_summary") or {}
    answer_property = followup_answer_data.get("property_summary") or {}
    for field in ("normalized_address", "block", "lot"):
        expected = main_property.get(field)
        actual = answer_property.get(field)
        if expected is not None and actual is not None and expected != actual:
            mismatches.append(field)
    main_zoning = current_development_analysis.get("applicable_zoning") or {}
    answer_zoning = followup_answer_data.get("applicable_zoning") or {}
    for field in ("base_zoning", "redevelopment_plan", "subdistrict"):
        expected = main_zoning.get(field)
        actual = answer_zoning.get(field)
        if expected is not None and actual is not None and expected != actual:
            mismatches.append(field)
    for field in ("scenario_version_id", "max_stories", "max_height_ft", "unit_range", "parking", "approval_path"):
        expected = current_development_analysis.get(field)
        actual = followup_answer_data.get(field)
        if expected is not None and actual is not None and expected != actual:
            mismatches.append(field)
    return list(dict.fromkeys(mismatches))
