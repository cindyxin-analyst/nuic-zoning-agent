from __future__ import annotations
from src.skills.models import SkillPlan, SkillPlanStep, SkillRoute
from src.skills.registry import RuntimeSkillRegistry, SkillRegistryError

class SkillPlanner:
    def __init__(self, registry: RuntimeSkillRegistry): self.registry=registry

    def plan(self, route: SkillRoute, *, has_property_context=False, has_zoning_context=False, has_validated_calculation=False, has_complete_analysis=False, full_analysis=False) -> SkillPlan:
        if route.selected_skill is None: return SkillPlan(route=route, steps=[])
        target=route.selected_skill
        if full_analysis:
            names=["zoning-feasibility","approval-roadmap","development-scenario-analysis","feasibility-report"]
        elif target=="approval-roadmap":
            names=[target] if has_property_context and has_zoning_context else ["zoning-feasibility",target]
        elif target=="development-scenario-analysis":
            names=[target] if has_validated_calculation else ["zoning-feasibility",target]
        elif target=="feasibility-report":
            names=[target] if has_complete_analysis else ["zoning-feasibility","approval-roadmap","development-scenario-analysis",target]
        else: names=[target]
        steps=[]
        try:
            self.registry.validate()
            for index,name in enumerate(names):
                skill=self.registry.get(name)
                if skill.metadata.status!="active": raise SkillRegistryError("SKILL_DISABLED")
                steps.append(SkillPlanStep(skill_name=name, prerequisite_only=index<len(names)-1 and name!=target, reason="Required prerequisite." if name!=target else "Matched requested workflow."))
        except SkillRegistryError as exc:
            return SkillPlan(route=route, steps=steps, blocked_reason=str(exc))
        return SkillPlan(route=route, steps=steps)
