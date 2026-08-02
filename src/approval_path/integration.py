from __future__ import annotations
from typing import Any

from src.approval_path.building_code import screen_building_code_feasibility
from src.approval_path.checklists import derive_missing_project_information, derive_required_professionals
from src.approval_path.graph import build_approval_path
from src.approval_path.utility import get_jcmua_review_requirements


def analyze_approval_path(
    *, property_context: Any, zoning_context: Any, zoning_rules: Any, scenario: Any,
    procedural_requirements: list | None = None, environmental_constraints: Any = None,
    building_assumptions: dict | None = None, planning_precedents=None,
) -> dict:
    utility = get_jcmua_review_requirements(property_context, scenario, environmental_constraints)
    code = screen_building_code_feasibility(scenario, building_assumptions, property_context)
    path = build_approval_path(
        property_context, zoning_context, zoning_rules, scenario,
        procedural_requirements or [], environmental_constraints, utility, code,
        planning_precedents,
    )
    professionals = derive_required_professionals(scenario, path, environmental_constraints, code)
    missing = derive_missing_project_information(property_context, scenario, utility, code, path)
    if missing:
        path.missing_information = missing
        if path.overall_status not in {"DEPENDENCY_CYCLE"}:
            path.overall_status = "APPROVAL_PATH_INCOMPLETE"
    return {
        "utility_review": utility,
        "building_code_screening": code,
        "agency_review_requirements": utility.utility_requirements,
        "approval_path": path,
        "required_professionals": professionals,
        "missing_project_information": missing,
    }


def attach_approval_path_to_analysis(analysis, **kwargs):
    update = analyze_approval_path(**kwargs)
    payload = analysis.model_dump() if hasattr(analysis, "model_dump") else dict(analysis)
    payload.update(update)
    return analysis.__class__.model_validate(payload) if hasattr(analysis.__class__, "model_validate") else payload
