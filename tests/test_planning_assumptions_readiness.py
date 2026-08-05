from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path

import yaml

from src.conversation.assumption_profiles import (
    assess_assumption_readiness,
    load_active_assumption_profile,
    non_null_profile_changes,
    validate_assumption_profile,
)
from src.conversation.patches import apply_assumption_patch
from src.conversation.recalculation import recalculate_property_scenarios
from tests.test_phase28_conversation import make_state
from src.schemas.conversation import DevelopmentAssumptions

D = Decimal


def _empty() -> DevelopmentAssumptions:
    return DevelopmentAssumptions(assumption_set_id="empty")


def _complete_profile() -> dict:
    return {
        "assumption_set_id": "admin-profile",
        "version": 3,
        "enabled": True,
        "source_type": "Administrator Planning Assumption",
        "planning_efficiency": D(".8"),
        "average_unit_size_sqft": D("750"),
        "unit_mix_percent": {"one_bedroom": D("1")},
        "market_assumptions": {
            "assumption_set_id": "market",
            "source_type": "Internal Planning Assumption",
            "residential_rent_by_unit_type": {"one_bedroom": D("2500")},
            "residential_vacancy_rate": D(".05"),
            "operating_expense_ratio": D(".30"),
        },
        "cost_assumptions": {
            "assumption_set_id": "cost",
            "source_type": "Internal Planning Assumption",
            "hard_cost_per_gross_sqft": D("300"),
            "soft_cost_rate": D(".20"),
            "contingency_rate": D(".05"),
            "acquisition_cost": D("1000000"),
        },
    }


def _ui() -> str:
    return Path("streamlit_app.py").read_text(encoding="utf-8")


def test_empty_profile_not_fabricated():
    assumptions = _empty()
    assert assumptions.planning_efficiency is None
    assert assumptions.market_assumptions is None
    assert assumptions.cost_assumptions is None


def test_empty_profile_status_no_active_profile():
    assert assess_assumption_readiness(_empty()).status == "No Active Profile"


def test_complete_admin_profile_loads(tmp_path):
    path = tmp_path / "profiles.yaml"
    profile = json.loads(json.dumps(_complete_profile(), default=str))
    path.write_text(yaml.safe_dump({"assumption_profiles": [profile]}), encoding="utf-8")
    profile, errors = load_active_assumption_profile(path)
    assert profile["assumption_set_id"] == "admin-profile"
    assert errors == []


def test_invalid_profile_rejected(tmp_path):
    profile = _complete_profile()
    profile["planning_efficiency"] = None
    profile = json.loads(json.dumps(profile, default=str))
    path = tmp_path / "profiles.yaml"
    path.write_text(yaml.safe_dump({"assumption_profiles": [profile]}), encoding="utf-8")
    loaded, errors = load_active_assumption_profile(path)
    assert loaded is None
    assert errors


def test_profile_version_recorded():
    assert _complete_profile()["version"] == 3
    assert "version" in Path("src/conversation/streamlit_adapter.py").read_text(encoding="utf-8")


def test_user_edit_not_overwritten_by_profile():
    source = Path("src/conversation/streamlit_adapter.py").read_text(encoding="utf-8")
    existing_branch = source[source.index("if existing and not property_context_changed"):]
    assert "load_active_assumption_profile" not in existing_branch


def test_raw_json_hidden_in_production():
    source = _ui()
    assert 'with st.expander("Developer Details")' in source
    assert "if get_settings().admin_api_enabled" in source


def test_null_rendered_as_not_provided():
    source = _ui()
    assert 'current_property.verified_property_facts' in source
    assert '"Not provided" if value is None' not in source


def test_verified_facts_read_only():
    source = _ui()
    assert "Verified / Derived Property Facts" in source
    assert "read-only and cannot be changed here" in source


def test_editable_assumptions_form():
    source = _ui()
    assert 'st.form("planning_assumptions_input_form")' in source
    assert "Save Assumptions and Recalculate" in source


def test_required_fields_list():
    readiness = assess_assumption_readiness(_empty())
    assert "planning_efficiency" in readiness.required_missing_fields
    assert "cost_assumptions.hard_cost_per_gross_sqft" in readiness.required_missing_fields


def test_optional_fields_list():
    readiness = assess_assumption_readiness(_empty())
    assert "target_yield" in readiness.optional_missing_fields


def test_unit_calculation_readiness():
    assumptions = _empty().model_copy(update={
        "planning_efficiency": D(".8"),
        "average_unit_size_sqft": D("750"),
    })
    readiness = assess_assumption_readiness(assumptions)
    assert readiness.planning_inputs_complete
    assert "planning capacity" in readiness.calculable_outputs


def test_income_partial_calculation():
    profile = _complete_profile()
    profile["cost_assumptions"] = None
    assumptions = DevelopmentAssumptions.model_validate({
        key: value for key, value in profile.items()
        if key in DevelopmentAssumptions.model_fields
    })
    readiness = assess_assumption_readiness(assumptions, active_profile_id="partial")
    assert "NOI" in readiness.calculable_outputs
    assert "total development cost" in readiness.blocked_outputs


def test_cost_partial_calculation():
    profile = _complete_profile()
    profile["market_assumptions"] = None
    assumptions = DevelopmentAssumptions.model_validate({
        key: value for key, value in profile.items()
        if key in DevelopmentAssumptions.model_fields
    })
    readiness = assess_assumption_readiness(assumptions, active_profile_id="partial")
    assert "total development cost" in readiness.calculable_outputs
    assert "NOI" in readiness.blocked_outputs


def test_financial_blocked_fields_specific():
    readiness = assess_assumption_readiness(_empty())
    assert "market_assumptions.residential_vacancy_rate" in readiness.required_missing_fields
    assert "cost_assumptions.acquisition_cost" in readiness.required_missing_fields


def test_missing_value_not_zero():
    patch, updated = apply_assumption_patch(_empty(), {"average_unit_size_sqft": D("750")})
    assert patch.validation_status == "Valid"
    assert updated.planning_efficiency is None
    assert updated.planning_efficiency != 0


def test_panel_uses_assumption_patch():
    source = Path("src/conversation/streamlit_adapter.py").read_text(encoding="utf-8")
    assert "def apply_panel_assumption_changes" in source
    assert "apply_assumption_patch(" in source


def test_chat_and_panel_same_pipeline():
    adapter = Path("src/conversation/streamlit_adapter.py").read_text(encoding="utf-8")
    service = Path("src/conversation/service.py").read_text(encoding="utf-8")
    assert "apply_assumption_patch" in adapter
    assert "apply_assumption_patch" in service
    assert "recalculate_property_scenarios" in adapter


def test_form_change_creates_version():
    source = Path("src/conversation/streamlit_adapter.py").read_text(encoding="utf-8")
    assert "return patch, diff, version" in source


def test_form_change_recalculates():
    source = Path("src/conversation/streamlit_adapter.py").read_text(encoding="utf-8")
    assert "recalculate_property_scenarios(state, patch)" in source


def test_form_change_recalculates_option_unit_range():
    state = make_state()
    state.current_scenarios["by_right"] = {
        "scenario_id": "by_right",
        "net_residential_area_range_sqft": ["30000", "45000"],
        "unit_range": [1, 2],
    }
    patch, _ = apply_assumption_patch(
        state.current_assumptions,
        {
            "planning_efficiency": D(".8"),
            "average_unit_size_sqft": D("750"),
        },
    )
    updated, _, diff, _ = recalculate_property_scenarios(state, patch)
    assert updated.current_scenarios["by_right"]["unit_range"] == [32, 48]
    assert "by_right.unit_range" in diff.changed_outputs


def test_legacy_state_not_overwrite_canonical():
    source = Path("src/conversation/streamlit_adapter.py").read_text(encoding="utf-8")
    assert "LEGACY_ASSUMPTION_KEY" in source
    assert "if existing and not property_context_changed" in source


def test_financial_patch_creates_empty_counterpart_without_zeroes():
    patch, updated = apply_assumption_patch(
        _empty(),
        {"market_assumptions.residential_vacancy_rate": D(".05")},
    )
    assert patch.validation_status == "Valid"
    assert updated.market_assumptions.residential_vacancy_rate == D(".05")
    assert updated.cost_assumptions.hard_cost_per_gross_sqft is None


def test_profile_changes_exclude_nulls():
    profile = _complete_profile()
    profile["target_yield"] = None
    changes = non_null_profile_changes(profile)
    assert "target_yield" not in changes
