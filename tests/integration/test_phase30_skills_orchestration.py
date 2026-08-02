from fastapi.testclient import TestClient
from src.api import create_app
from src.settings import Settings
from src.skills.orchestration import load_runtime_registry,orchestrate_compatibly

def test_phase30_runtime_registry_and_api():
    registry=load_runtime_registry()
    assert registry.health()["status"]=="healthy"
    response=TestClient(create_app()).get("/api/v1/runtime-skills")
    assert response.status_code==200 and len(response.json()["skills"])==4
    assert "root" not in response.text.casefold() and "skill.md" not in response.text.casefold()

def test_shadow_preserves_existing_result(monkeypatch):
    monkeypatch.setenv("NUIC_RUNTIME_SKILLS_MODE","shadow")
    expected={"property":{"block":"1"},"calculations":{"units":4},"sources":["official"]}
    actual,audit=orchestrate_compatibly("What can I build here?",lambda:expected)
    assert actual==expected
    assert audit["mode"]=="shadow" and audit["selected_skills"]==["zoning-feasibility"]

def test_disabled_has_no_skill_side_effect(monkeypatch):
    monkeypatch.setenv("NUIC_RUNTIME_SKILLS_MODE","disabled")
    actual,audit=orchestrate_compatibly("What can I build here?",lambda:{"status":"same"})
    assert actual=={"status":"same"} and audit is None

def test_settings_default_to_shadow():
    assert Settings().nuic_runtime_skills_mode=="shadow"
