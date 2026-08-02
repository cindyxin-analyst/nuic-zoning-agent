from src.skills.loader import RuntimeSkillLoader
from src.skills.registry import RuntimeSkillRegistry
from src.skills.router import RuntimeSkillRouter
from src.skills.planner import SkillPlanner

def planner():
    registry=RuntimeSkillRegistry()
    for item in RuntimeSkillLoader("skills").load_all(): registry.register(item)
    return SkillPlanner(registry)

def names(plan): return [s.skill_name for s in plan.steps]
def test_full_plan(): assert names(planner().plan(RuntimeSkillRouter().route("What can I build here?"),full_analysis=True))==["zoning-feasibility","approval-roadmap","development-scenario-analysis","feasibility-report"]
def test_approval_context_variants():
    route=RuntimeSkillRouter().route("What approvals do I need?")
    assert names(planner().plan(route,has_property_context=True,has_zoning_context=True))==["approval-roadmap"]
    assert names(planner().plan(route))==["zoning-feasibility","approval-roadmap"]
def test_scenario_context_variants():
    route=RuntimeSkillRouter().route("Give me scenarios")
    assert names(planner().plan(route,has_validated_calculation=True))==["development-scenario-analysis"]
    assert names(planner().plan(route))==["zoning-feasibility","development-scenario-analysis"]
def test_report_context_variants():
    route=RuntimeSkillRouter().route("Generate report")
    assert names(planner().plan(route,has_complete_analysis=True))==["feasibility-report"]
    assert names(planner().plan(route))[-1]=="feasibility-report"
