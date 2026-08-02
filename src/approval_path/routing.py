from __future__ import annotations
from typing import Any

from src.approval_path.common import text_contains
from src.schemas.regulatory_precedence import ProceduralRequirement


def determine_board_and_land_use_route(
    zoning_rules: Any, procedural_requirements: list[ProceduralRequirement] | list[dict],
    scenario: Any, precedent_context=None,
) -> dict:
    """Resolve current-rule route. Precedents are deliberately never decisive."""
    requirements = [
        item if isinstance(item, ProceduralRequirement) else ProceduralRequirement.model_validate(item)
        for item in (procedural_requirements or [])
    ]
    text = " ".join(
        [str(zoning_rules), str(scenario)] +
        [f"{r.requirement_type} {r.description} {r.board_jurisdiction}" for r in requirements]
    ).casefold()
    routes, basis = [], []
    if "subdivision" in text:
        routes.append("Planning Board"); basis.append("subdivision")
    elif "site plan" in text:
        routes.append("Planning Board"); basis.append("site plan")
    if any(r.d_variance or r.zoning_board for r in requirements) or any(x in text for x in ("d variance", "use variance", "zoning board")):
        routes.append("Zoning Board of Adjustment"); basis.append("variance")
    elif any(r.planning_board for r in requirements) or "planning board" in text:
        routes.append("Planning Board"); basis.append("site plan or subdivision")
    if "conditional use" in text or "conditional-use" in text:
        if "Planning Board" not in routes: routes.append("Planning Board")
        basis.append("conditional use")
    if any(x in text for x in ("redevelopment deviation", "rdp deviation", "plan deviation")):
        if "Planning Board" not in routes: routes.append("Planning Board")
        basis.append("redevelopment-plan deviation")
    if "waiver" in text: basis.append("waiver")
    if "historic" in text: basis.append("historic review")
    if not routes and any(x in text for x in ("variance", "deviation")):
        return {"board_route": None, "route_status": "BOARD_ROUTE_NOT_VERIFIED", "path_type": "Not Yet Determinable", "basis": basis or ["unverified relief trigger"], "precedent_controlling": False}
    if len(set(routes)) > 1:
        return {"board_route": " / ".join(dict.fromkeys(routes)), "route_status": "Requires Confirmation", "path_type": "Mixed / multi-agency path", "basis": basis, "precedent_controlling": False}
    if routes:
        board = routes[0]
        return {"board_route": board, "route_status": "Likely Required", "path_type": f"{board.replace(' of Adjustment','')} path", "basis": basis, "precedent_controlling": False}
    return {"board_route": None, "route_status": "Administrative Review", "path_type": "By-right administrative path", "basis": ["no verified discretionary trigger supplied"], "precedent_controlling": False}
