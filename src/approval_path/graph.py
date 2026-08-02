from __future__ import annotations
from typing import Any

from src.approval_path.common import text_contains
from src.approval_path.routing import determine_board_and_land_use_route
from src.schemas.approval_path import ApprovalPathResult, ApprovalPathStep


def validate_approval_dependencies(steps: list[ApprovalPathStep]) -> tuple[bool, list[str]]:
    ids = {s.step_id for s in steps}
    graph = {s.step_id: [p for p in s.prerequisites if p in ids] for s in steps}
    visiting, done = set(), set()
    def visit(node):
        if node in visiting: return False
        if node in done: return True
        visiting.add(node)
        for parent in graph[node]:
            if not visit(parent): return False
        visiting.remove(node); done.add(node); return True
    valid = all(visit(node) for node in graph)
    return valid, [] if valid else ["DEPENDENCY_CYCLE"]


def _step(identifier, phase, title, trigger, status="Likely Required", prereq=(), docs=(), pros=(), agency=None):
    return ApprovalPathStep(
        step_id=identifier, sequence=1, phase=phase, title=title,
        description=f"{title} for preliminary project implementation.",
        responsible_agency=agency, trigger=trigger, status=status,
        prerequisites=list(prereq), required_documents=list(docs),
        required_professionals=list(pros),
    )


def build_approval_path(
    property_context: Any, zoning_context: Any, zoning_rules: Any, scenario: Any,
    procedural_requirements: list, environmental_constraints: Any,
    utility_review: Any, building_code_screening: Any, planning_precedents=None,
) -> ApprovalPathResult:
    route = determine_board_and_land_use_route(zoning_rules, procedural_requirements, scenario, planning_precedents)
    steps = [
        _step("survey", "Due diligence", "Boundary and topographic survey", "Project design basis", docs=("signed and sealed survey",), pros=("surveyor",)),
        _step("existing_conditions", "Due diligence", "Existing-condition documentation", "Existing building or site", prereq=("survey",)),
        _step("concept_design", "Design", "Concept design", "Proposed development", prereq=("survey", "existing_conditions"), pros=("New Jersey licensed architect",)),
        _step("zoning_review", "Land use", "Zoning confirmation", "All development", prereq=("concept_design",)),
    ]
    prior = ["zoning_review"]
    if route["board_route"]:
        board_id = "zoning_board" if "Zoning" in route["board_route"] else "planning_board"
        steps.append(_step(board_id, "Land use", f"{route['board_route']} application", ", ".join(route["basis"]), "Requires Confirmation", prereq=("zoning_review",), docs=("board application", "site plan"), pros=("land-use attorney",), agency=route["board_route"]))
        prior = [board_id]
    env_text = str(environmental_constraints).casefold()
    if any(x in env_text for x in ("flood", "wetland", "waterfront", "contaminat", "environmental review")):
        steps.append(_step("environmental_review", "Agency review", "Environmental due diligence and agency review", "Environmental screening finding", "Requires Confirmation", prereq=("survey",), pros=("environmental consultant",), agency="NJDEP or applicable environmental agency"))
        prior.append("environmental_review")
    if "historic" in env_text or text_contains(zoning_context, ("historic",)):
        steps.append(_step("historic_review", "Agency review", "Historic-status confirmation and review", "Historic property or district indicator", "Requires Confirmation", prereq=("concept_design",), pros=("historic preservation specialist",), agency="Historic Preservation Commission"))
        prior.append("historic_review")
    if getattr(utility_review, "utility_requirements", None) or (isinstance(utility_review, dict) and utility_review.get("utility_requirements")):
        steps.append(_step("jcmua_review", "Utility review", "JCMUA review and capacity confirmation", "Utility review trigger", "Requires Confirmation", prereq=("concept_design",), docs=("utility plan", "demand and flow calculations"), pros=("professional engineer",), agency="JCMUA"))
        prior.append("jcmua_review")
    steps.extend([
        _step("construction_documents", "Construction", "Construction documents", "Project proceeds after prior reviews", prereq=tuple(dict.fromkeys(prior)), pros=("New Jersey licensed architect",)),
        _step("building_code_review", "Permitting", "Building-code plan review", "Construction work", prereq=("construction_documents",), agency="Jersey City Construction Code"),
        _step("building_permit", "Permitting", "Building permit", "Permit-required construction", "Requires Confirmation", prereq=("building_code_review",), agency="Jersey City Construction Code"),
        _step("trade_permits", "Permitting", "Trade permits", "Plumbing, electrical, mechanical or fire work", "Requires Confirmation", prereq=("building_permit",)),
        _step("inspections", "Closeout", "Required inspections", "Permitted construction", prereq=("building_permit", "trade_permits")),
        _step("certificate_of_occupancy", "Closeout", "Certificate of Occupancy", "Occupancy after completed permitted work", "Requires Confirmation", prereq=("inspections",), agency="Jersey City Construction Code"),
    ])
    valid, failures = validate_approval_dependencies(steps)
    if not valid:
        return ApprovalPathResult(project_path_type="Not Yet Determinable", board_route=route["board_route"], steps=[], audit_steps=steps, risk_notes=failures + ["Requires Manual Review"], overall_status="DEPENDENCY_CYCLE")
    for sequence, step in enumerate(steps, 1): step.sequence = sequence
    agencies = list(dict.fromkeys(s.responsible_agency for s in steps if s.responsible_agency))
    professionals = list(dict.fromkeys(p for s in steps for p in s.required_professionals))
    return ApprovalPathResult(
        project_path_type=route["path_type"], board_route=route["board_route"],
        steps=steps, critical_path_step_ids=[s.step_id for s in steps],
        required_professionals=professionals, required_agencies=agencies,
        pre_application_recommendations=["Confirm zoning and agency submission requirements before completing permit drawings."],
        risk_notes=["By-right zoning status does not eliminate building-permit, code, utility, or agency review."],
        overall_status="PARTIAL_RESULT" if route["route_status"] in {"Requires Confirmation", "BOARD_ROUTE_NOT_VERIFIED"} else "Preliminary",
    )
