from src.skills.bindings import LOGICAL_TOOL_NAMES,SkillBindingRegistry
from src.skills.executor import RuntimeSkillExecutor
from src.skills.loader import RuntimeSkillLoader
from src.skills.planner import SkillPlanner
from src.skills.registry import RuntimeSkillRegistry
from src.skills.router import RuntimeSkillRouter

def setup():
    registry=RuntimeSkillRegistry()
    for item in RuntimeSkillLoader("skills").load_all(): registry.register(item)
    bindings=SkillBindingRegistry({name:(lambda context,n=name:{f"{n}_done":True}) for name in LOGICAL_TOOL_NAMES})
    return registry,bindings
def test_executor_order_and_partial_results():
    registry,bindings=setup(); plan=SkillPlanner(registry).plan(RuntimeSkillRouter().route("maximum height"))
    result=RuntimeSkillExecutor(registry,bindings).execute(plan,{"address":"x"})
    assert result.status=="completed"
    assert [s.logical_tool for s in result.trace.steps][0:3]==["resolve_address","get_parcel","get_zoning"]
def test_executor_stops_on_binding_failure():
    registry,_=setup(); bindings=SkillBindingRegistry({"resolve_address":lambda c:{"ok":True}})
    plan=SkillPlanner(registry).plan(RuntimeSkillRouter().route("maximum height"))
    result=RuntimeSkillExecutor(registry,bindings).execute(plan,{})
    assert result.status=="partial" and result.error_code=="SKILL_BINDING_MISSING"
