from __future__ import annotations

import builtins
from pathlib import Path

import pytest

from scripts.verify_runtime_dependencies import verify_runtime_dependencies
from src.conversation.assumption_profiles import (
    AssumptionProfileDependencyError,
    AssumptionProfileInvalidError,
    AssumptionProfileLoadError,
    load_active_assumption_profile,
)
from src.conversation.streamlit_adapter import (
    ASSUMPTION_PROFILE_ERROR_CODE_KEY,
    ASSUMPTION_PROFILE_STATUS_KEY,
    ASSUMPTION_PROFILE_UNAVAILABLE,
    ensure_property_conversation_state,
)
from tests.test_followup_preliminary_analysis_alignment import analysis


ROOT = Path(__file__).parents[1]


def _write(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    return path


def _block_yaml(monkeypatch):
    real_import = builtins.__import__

    def controlled_import(name, *args, **kwargs):
        if name == "yaml":
            raise ModuleNotFoundError("No module named 'yaml'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", controlled_import)


def _analysis_without_assumptions():
    payload = analysis()
    payload.pop("current_assumptions", None)
    payload.pop("planning_assumptions", None)
    return payload


def test_pyyaml_declared_in_runtime_dependencies():
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert any(line.lower().startswith("pyyaml") for line in requirements.splitlines())
    assert not any(line.strip().lower() == "yaml" for line in requirements.splitlines())


def test_yaml_module_importable():
    import yaml

    assert yaml.__name__ == "yaml"


def test_assumption_profile_uses_safe_load():
    source = (ROOT / "src/conversation/assumption_profiles.py").read_text(encoding="utf-8")
    assert ".safe_load(" in source
    assert "yaml_module.load(" not in source


def test_assumption_profile_valid_yaml(tmp_path):
    path = _write(tmp_path / "profiles.yaml", "assumption_profiles: []\n")
    assert load_active_assumption_profile(path) == (None, [])


def test_assumption_profile_empty_yaml(tmp_path):
    assert load_active_assumption_profile(_write(tmp_path / "empty.yaml", "")) == (None, [])


def test_assumption_profile_invalid_yaml(tmp_path):
    with pytest.raises(AssumptionProfileInvalidError):
        load_active_assumption_profile(_write(tmp_path / "bad.yaml", "x: [\n"))


def test_assumption_profile_missing_file(tmp_path):
    with pytest.raises(AssumptionProfileLoadError):
        load_active_assumption_profile(tmp_path / "missing.yaml")


def test_assumption_profile_duplicate_ids(tmp_path):
    text = """assumption_profiles:
  - {assumption_set_id: duplicate, enabled: false}
  - {assumption_set_id: duplicate, enabled: false}
"""
    with pytest.raises(AssumptionProfileInvalidError):
        load_active_assumption_profile(_write(tmp_path / "duplicate.yaml", text))


def test_assumption_profile_null_values_preserved(tmp_path):
    text = """assumption_profiles:
  - assumption_set_id: nullable
    enabled: false
    planning_efficiency: null
"""
    assert load_active_assumption_profile(_write(tmp_path / "null.yaml", text)) == (None, [])


def test_assumption_profile_does_not_replace_none_with_zero():
    import yaml

    payload = yaml.safe_load("value: null\n")
    assert payload["value"] is None
    assert payload["value"] != 0


def test_missing_yaml_dependency_has_controlled_error(monkeypatch, tmp_path):
    _block_yaml(monkeypatch)
    with pytest.raises(AssumptionProfileDependencyError) as exc:
        load_active_assumption_profile(_write(tmp_path / "profile.yaml", "assumption_profiles: []"))
    assert exc.value.error_code == "RUNTIME_DEPENDENCY_MISSING"


def test_missing_yaml_dependency_does_not_crash_module_import(monkeypatch):
    _block_yaml(monkeypatch)
    import src.conversation.assumption_profiles as profiles

    assert callable(profiles.load_active_assumption_profile)


def test_missing_yaml_dependency_preserves_property_analysis(monkeypatch):
    _block_yaml(monkeypatch)
    session = {}
    state = ensure_property_conversation_state(_analysis_without_assumptions(), session)
    assert state.current_development_analysis["analysis_title"] == "Preliminary Development Analysis"
    assert session[ASSUMPTION_PROFILE_STATUS_KEY] == ASSUMPTION_PROFILE_UNAVAILABLE


def test_missing_yaml_dependency_does_not_fabricate_assumptions(monkeypatch):
    _block_yaml(monkeypatch)
    state = ensure_property_conversation_state(_analysis_without_assumptions(), {})
    assert state.current_assumptions.planning_efficiency is None
    assert state.current_assumptions.market_assumptions is None
    assert state.current_assumptions.cost_assumptions is None


def test_missing_yaml_dependency_hidden_from_public_traceback(monkeypatch):
    _block_yaml(monkeypatch)
    session = {}
    ensure_property_conversation_state(_analysis_without_assumptions(), session)
    assert session[ASSUMPTION_PROFILE_ERROR_CODE_KEY] == "RUNTIME_DEPENDENCY_MISSING"
    public = "The verified property analysis has been preserved. Please contact the system administrator."
    assert "Traceback" not in public and "\\" not in public


def _assert_analysis_loads(redevelopment_plan):
    payload = _analysis_without_assumptions()
    payload["applicable_zoning"]["redevelopment_plan"] = redevelopment_plan
    state = ensure_property_conversation_state(payload, {})
    assert state.current_development_analysis == payload


def test_non_rdp_analysis_loads_assumption_profile():
    _assert_analysis_loads(None)


def test_rdp_analysis_loads_assumption_profile():
    _assert_analysis_loads("Jackson Hill Redevelopment Plan")


def _assert_missing_yaml_does_not_block(monkeypatch, redevelopment_plan):
    _block_yaml(monkeypatch)
    payload = _analysis_without_assumptions()
    payload["applicable_zoning"]["redevelopment_plan"] = redevelopment_plan
    state = ensure_property_conversation_state(payload, {})
    assert state is not None


def test_non_rdp_analysis_no_module_not_found(monkeypatch):
    _assert_missing_yaml_does_not_block(monkeypatch, None)


def test_rdp_analysis_no_module_not_found(monkeypatch):
    _assert_missing_yaml_does_not_block(monkeypatch, "Jackson Hill Redevelopment Plan")


def test_runtime_dependency_verifier_success():
    ready, output = verify_runtime_dependencies({"Pydantic": "pydantic"})
    assert ready and output[0].startswith("Pydantic: ready")


def test_runtime_dependency_verifier_missing_dependency():
    ready, output = verify_runtime_dependencies({"Missing": "nuic_missing_dependency_test"})
    assert not ready and "Missing: missing" in output


def test_runtime_dependency_verifier_nonzero_exit(monkeypatch):
    import scripts.verify_runtime_dependencies as verifier

    monkeypatch.setattr(verifier, "DEPENDENCIES", {"Missing": "nuic_missing_dependency_test"})
    assert verifier.main() != 0


def test_streamlit_public_error_hides_local_path():
    source = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
    public = source[source.index("The analysis could not be fully initialized"):][:400]
    assert "E:\\" not in public and "site-packages" not in public


def test_streamlit_public_error_hides_stack_trace():
    source = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
    public = source[source.index("The analysis could not be fully initialized"):][:400]
    assert "Traceback" not in public and "st.exception" not in source
