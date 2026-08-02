import pytest
from src.skills.bindings import LOGICAL_TOOL_NAMES,SkillBindingError,SkillBindingRegistry

def test_all_logical_names_are_allowlisted():
    assert len(LOGICAL_TOOL_NAMES)==11 and "calculate_development_envelope" in LOGICAL_TOOL_NAMES
def test_binding_invocation_and_name():
    registry=SkillBindingRegistry({"resolve_address":lambda context:{"resolved":context["address"]}})
    assert registry.invoke("resolve_address",{"address":"x"})=={"resolved":"x"}
    assert "lambda" in registry.actual_name("resolve_address")
def test_missing_and_arbitrary_binding_fail():
    registry=SkillBindingRegistry()
    with pytest.raises(SkillBindingError,match="MISSING"): registry.invoke("resolve_address",{})
    with pytest.raises(SkillBindingError,match="NOT_ALLOWED"): registry.invoke("__import__",{})
def test_exception_is_stable():
    def fail(_): raise RuntimeError("secret internal detail")
    registry=SkillBindingRegistry({"get_parcel":fail})
    with pytest.raises(SkillBindingError,match="SKILL_STEP_FAILED"): registry.invoke("get_parcel",{})
