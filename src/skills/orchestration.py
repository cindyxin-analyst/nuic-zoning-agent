from __future__ import annotations
from pathlib import Path
from typing import Callable, Any
from src.settings import get_settings
from src.skills.loader import RuntimeSkillLoader
from src.skills.registry import RuntimeSkillRegistry
from src.skills.router import RuntimeSkillRouter
from src.skills.planner import SkillPlanner
from src.skills.trace import public_trace

def load_runtime_registry(root=None, *, strict=None):
    settings=get_settings()
    configured=Path(root or settings.nuic_runtime_skills_root)
    if not configured.is_absolute(): configured=Path.cwd()/configured
    loader=RuntimeSkillLoader(configured,strict=settings.nuic_runtime_skills_strict if strict is None else strict)
    registry=RuntimeSkillRegistry()
    for skill in loader.load_all(): registry.register(skill)
    registry.validate()
    return registry

def orchestrate_compatibly(question: str, existing_orchestrator: Callable[[],Any], *, context=None) -> tuple[Any,dict|None]:
    """Disabled/shadow compatibility boundary; active services remain explicit."""
    settings=get_settings()
    if settings.nuic_runtime_skills_mode=="disabled": return existing_orchestrator(),None
    registry=load_runtime_registry()
    route=RuntimeSkillRouter().route(question,has_property_context=bool(context))
    plan=SkillPlanner(registry).plan(route,has_property_context=bool(context),has_zoning_context=bool((context or {}).get("zoning_context")))
    result=existing_orchestrator()
    audit={
        "mode":settings.nuic_runtime_skills_mode,
        "selected_skills":[step.skill_name for step in plan.steps],
        "skill_versions":{step.skill_name:registry.get(step.skill_name).metadata.version for step in plan.steps},
        "routing_basis":route.routing_basis,
        "result_status":"shadow_completed" if settings.nuic_runtime_skills_mode=="shadow" else "active_compatibility_completed",
    }
    return result,audit
