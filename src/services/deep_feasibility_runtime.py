from __future__ import annotations

import os
from typing import Any

from src.approval_path.integration import attach_approval_path_to_analysis
from src.environmental.service import (
    analyze_environmental_constraints,
    attach_environmental_constraints,
)
from src.planning_precedents.analysis import attach_precedents_to_analysis
from src.planning_precedents.repository import load_precedent_cases
from src.planning_precedents.similarity import find_similar_precedent_cases
from src.schemas.development_analysis import (
    DeepFeasibilityRuntimeStatus,
    DevelopmentAnalysis,
)
from src.settings import get_settings

FINANCIAL_REQUIRED_INPUTS = [
    "Residential rents",
    "Hard cost",
    "Soft cost",
    "Vacancy",
    "Operating expenses",
    "Acquisition cost",
]


def ensure_environmental_constraints(
    analysis: DevelopmentAnalysis,
    property_context: dict[str, Any],
    *,
    force_refresh: bool = False,
    client=None,
) -> tuple[DevelopmentAnalysis, str, list[str]]:
    if analysis.environmental_constraints is not None and not force_refresh:
        status = analysis.environmental_constraints.overall_status
        return analysis, status, []
    settings = get_settings()
    if not settings.external_sources_enabled:
        return analysis, "Source Disabled", []
    geometry = property_context.get("parcel_geometry")
    if not geometry:
        return analysis, "Not Queried", ["Parcel geometry"]
    if os.environ.get("RUN_LIVE_NETWORK_TESTS") != "1":
        return analysis, "Not Queried", []
    try:
        result = analyze_environmental_constraints(
            geometry,
            parcel_id=property_context.get("parcel_id"),
            local_historic_district=property_context.get("historic_district"),
            client=client,
        )
        return attach_environmental_constraints(analysis, result), result.overall_status, []
    except Exception as exc:
        return analysis, "Query Failed", [f"Environmental provider: {type(exc).__name__}"]


def ensure_planning_precedents(
    analysis: DevelopmentAnalysis,
    property_context: dict[str, Any],
    zoning_context: dict[str, Any],
    scenario: dict[str, Any] | None,
) -> tuple[DevelopmentAnalysis, str]:
    try:
        cases = load_precedent_cases()
    except Exception:
        return analysis, "Index Unavailable"
    if not cases:
        return analysis, "Configured But Empty"
    try:
        matches = find_similar_precedent_cases(
            property_context, zoning_context, scenario, cases=cases
        )
        return attach_precedents_to_analysis(analysis, matches), (
            "Results Found" if matches else "Verified No Match"
        )
    except Exception:
        return analysis, "Search Failed"


def ensure_approval_path(
    analysis: DevelopmentAnalysis,
    property_context: dict[str, Any],
    zoning_context: dict[str, Any],
    scenario: dict[str, Any] | None,
) -> tuple[DevelopmentAnalysis, str, list[str]]:
    missing = []
    if not scenario:
        missing = ["project type", "proposed unit count"]
        return analysis, (
            "Approval route cannot be finalized because the project type "
            "and proposed unit count are not yet defined."
        ), missing
    try:
        updated = attach_approval_path_to_analysis(
            analysis,
            property_context=property_context,
            zoning_context=zoning_context,
            zoning_rules=[
                item.model_dump(mode="json") for item in analysis.development_standards
            ],
            scenario=scenario,
            procedural_requirements=[],
            environmental_constraints=analysis.environmental_constraints,
            planning_precedents=analysis.planning_precedents,
        )
        status = updated.approval_path.overall_status if updated.approval_path else "Not Determined"
        return updated, status, list(updated.missing_project_information)
    except Exception as exc:
        return analysis, "Approval Analysis Failed", [type(exc).__name__]


def ensure_financial_feasibility(
    analysis: DevelopmentAnalysis,
) -> tuple[DevelopmentAnalysis, str, list[str]]:
    if analysis.financial_feasibility is not None:
        return analysis, analysis.financial_feasibility.calculation_status, []
    return analysis, "Financial assumptions not yet provided.", FINANCIAL_REQUIRED_INPUTS


def hydrate_deep_feasibility(
    analysis: DevelopmentAnalysis,
    *,
    property_context: dict[str, Any],
    zoning_context: dict[str, Any],
    scenario: dict[str, Any] | None,
) -> DevelopmentAnalysis:
    analysis, environmental_status, environmental_issues = ensure_environmental_constraints(
        analysis, property_context
    )
    analysis, precedent_status = ensure_planning_precedents(
        analysis, property_context, zoning_context, scenario
    )
    analysis, approval_status, approval_missing = ensure_approval_path(
        analysis, property_context, zoning_context, scenario
    )
    analysis, financial_status, financial_missing = ensure_financial_feasibility(analysis)
    status = DeepFeasibilityRuntimeStatus(
        environmental_status=environmental_status,
        precedent_status=precedent_status,
        approval_status=approval_status,
        financial_status=financial_status,
        sources_configured=["environmental_gis", "planning_precedents", "agency_rules"],
        sources_queried=[
            name for name, value in (
                ("environmental_gis", environmental_status),
                ("planning_precedents", precedent_status),
                ("agency_rules", approval_status),
            )
            if value not in {"Not Queried", "Source Disabled"}
        ],
        sources_succeeded=[
            name for name, value in (
                ("environmental_gis", environmental_status),
                ("planning_precedents", precedent_status),
                ("agency_rules", approval_status),
            )
            if value in {
                "Verified", "Partially Verified", "Results Found",
                "Verified No Match", "Configured But Empty",
                "Preliminary Screening Complete", "APPROVAL_PATH_INCOMPLETE",
            }
        ],
        sources_failed=[
            name for name, value in (
                ("environmental_gis", environmental_status),
                ("planning_precedents", precedent_status),
                ("agency_rules", approval_status),
            )
            if value in {"Query Failed", "Search Failed", "Index Unavailable", "Approval Analysis Failed"}
        ],
        missing_inputs=list(dict.fromkeys([*approval_missing, *financial_missing])),
        configuration_issues=environmental_issues,
    )
    return analysis.model_copy(update={"deep_feasibility_runtime_status": status})
