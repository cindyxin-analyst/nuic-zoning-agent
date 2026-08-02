import pytest
from src.skills.loader import RuntimeSkillLoader
from src.skills.registry import RuntimeSkillRegistry,SkillRegistryError

def registry():
    result=RuntimeSkillRegistry()
    for item in RuntimeSkillLoader("skills").load_all(): result.register(item)
    return result

def test_registry_order_and_health():
    value=registry()
    assert [s.name for s in value.list()]==sorted(s.name for s in value.list())
    assert value.health()["status"]=="healthy"
    assert value.resolve_dependencies("approval-roadmap")==["zoning-feasibility","approval-roadmap"]

def test_duplicate_fails():
    value=registry()
    with pytest.raises(SkillRegistryError,match="DUPLICATE"): value.register(value.list()[0])

def test_missing_dependency_and_cycle_fail():
    value=registry(); skill=value.get("zoning-feasibility")
    value.reset(); value.register(skill.model_copy(update={"metadata":skill.metadata.model_copy(update={"depends_on":["missing"]})}))
    with pytest.raises(SkillRegistryError,match="MISSING"): value.validate()
    a=skill; b=skill.model_copy(update={"name":"other","metadata":skill.metadata.model_copy(update={"skill_id":"other","depends_on":["zoning-feasibility"]})})
    value.reset(); value.register(a.model_copy(update={"metadata":a.metadata.model_copy(update={"depends_on":["other"]})})); value.register(b)
    with pytest.raises(SkillRegistryError,match="CYCLE"): value.validate()

def test_disabled_not_resolved():
    value=registry(); item=value.get("zoning-feasibility")
    value.reset(); value.register(item.model_copy(update={"metadata":item.metadata.model_copy(update={"status":"disabled"})}))
    with pytest.raises(SkillRegistryError,match="DISABLED"): value.resolve_dependencies(item.name)
