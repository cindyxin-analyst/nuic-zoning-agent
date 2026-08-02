from __future__ import annotations

from pathlib import Path
from typing import Any

from src.conversation.patches import validate_development_assumptions
from src.schemas.assumption_readiness import AssumptionReadiness
from src.schemas.conversation import DevelopmentAssumptions

DEFAULT_PROFILE_PATH = Path("config/financial_assumptions.yaml")


class AssumptionProfileError(RuntimeError):
    """Base class for controlled assumption-profile initialization errors."""

    error_code = "ASSUMPTION_PROFILE_LOAD_FAILED"


class AssumptionProfileDependencyError(AssumptionProfileError):
    error_code = "RUNTIME_DEPENDENCY_MISSING"


class AssumptionProfileLoadError(AssumptionProfileError):
    error_code = "ASSUMPTION_PROFILE_LOAD_FAILED"


class AssumptionProfileInvalidError(AssumptionProfileError):
    error_code = "ASSUMPTION_PROFILE_INVALID"


def _get_yaml_module():
    try:
        import yaml
    except ModuleNotFoundError as exc:
        raise AssumptionProfileDependencyError(
            "PyYAML is required to load assumption profiles. "
            "Install project runtime dependencies before starting the app."
        ) from exc
    return yaml

PLANNING_REQUIRED = ("planning_efficiency", "average_unit_size_sqft")
MARKET_REQUIRED = (
    "unit_mix_percent",
    "market_assumptions.residential_rent_by_unit_type",
    "market_assumptions.residential_vacancy_rate",
    "market_assumptions.operating_expense_ratio",
)
COST_REQUIRED = (
    "cost_assumptions.hard_cost_per_gross_sqft",
    "cost_assumptions.soft_cost_rate",
    "cost_assumptions.contingency_rate",
    "cost_assumptions.acquisition_cost",
)
OPTIONAL_FIELDS = (
    "ground_floor_retail_sqft",
    "commercial_area_sqft",
    "parking_spaces_per_unit",
    "market_assumptions.commercial_rent_per_sqft_annual",
    "target_yield",
)


def _get(value: Any, path: str) -> Any:
    current = value.model_dump() if hasattr(value, "model_dump") else value
    for part in path.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def validate_assumption_profile(profile: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not profile.get("assumption_set_id"):
        errors.append("assumption_set_id is required")
    if not profile.get("version"):
        errors.append("version is required")
    if profile.get("source_type") != "Administrator Planning Assumption":
        errors.append("source_type must be Administrator Planning Assumption")
    try:
        assumptions = DevelopmentAssumptions.model_validate({
            key: value for key, value in profile.items()
            if key in DevelopmentAssumptions.model_fields
        })
        errors.extend(validate_development_assumptions(assumptions))
    except Exception as exc:
        errors.append(f"Invalid profile schema: {type(exc).__name__}")
        return errors
    missing = [
        field for field in (*PLANNING_REQUIRED, *MARKET_REQUIRED, *COST_REQUIRED)
        if _get(assumptions, field) in (None, {}, [])
    ]
    if missing:
        errors.append("Profile is incomplete: " + ", ".join(missing))
    return errors


def load_active_assumption_profile(
    path: str | Path = DEFAULT_PROFILE_PATH,
) -> tuple[dict[str, Any] | None, list[str]]:
    resolved = Path(path)
    if not resolved.is_file():
        raise AssumptionProfileLoadError("The assumption profile file is unavailable.")
    yaml_module = _get_yaml_module()
    try:
        raw = resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise AssumptionProfileLoadError(
            "The assumption profile file could not be read."
        ) from exc
    if not raw.strip():
        return None, []
    try:
        data = yaml_module.safe_load(raw)
    except yaml_module.YAMLError as exc:
        raise AssumptionProfileInvalidError(
            "The assumption profile file contains invalid YAML."
        ) from exc
    if data is None:
        return None, []
    if not isinstance(data, dict):
        raise AssumptionProfileInvalidError(
            "The assumption profile document must be a mapping."
        )
    profiles = data.get("assumption_profiles", [])
    if not isinstance(profiles, list) or any(not isinstance(item, dict) for item in profiles):
        raise AssumptionProfileInvalidError(
            "assumption_profiles must be a list of profile mappings."
        )
    profile_ids = [item.get("assumption_set_id") for item in profiles]
    duplicate_ids = {item for item in profile_ids if item and profile_ids.count(item) > 1}
    if duplicate_ids:
        raise AssumptionProfileInvalidError(
            "Duplicate assumption profile IDs are configured."
        )
    enabled = [
        item for item in profiles
        if item.get("enabled") is True
    ]
    if not enabled:
        return None, []
    if len(enabled) > 1:
        return None, ["Multiple active assumption profiles are configured."]
    errors = validate_assumption_profile(enabled[0])
    return (enabled[0] if not errors else None), errors


def non_null_profile_changes(profile: dict[str, Any]) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    for field in (*PLANNING_REQUIRED, *MARKET_REQUIRED, *COST_REQUIRED, *OPTIONAL_FIELDS):
        value = _get(profile, field)
        if value not in (None, {}, []):
            changes[field] = value
    return changes


def assess_assumption_readiness(
    assumptions: DevelopmentAssumptions,
    *,
    active_profile_id: str | None = None,
    profile_errors: list[str] | None = None,
) -> AssumptionReadiness:
    planning_missing = [field for field in PLANNING_REQUIRED if _get(assumptions, field) in (None, {}, [])]
    market_missing = [field for field in MARKET_REQUIRED if _get(assumptions, field) in (None, {}, [])]
    cost_missing = [field for field in COST_REQUIRED if _get(assumptions, field) in (None, {}, [])]
    optional_missing = [field for field in OPTIONAL_FIELDS if _get(assumptions, field) in (None, {}, [])]
    if profile_errors:
        status = "Invalid Profile"
    elif not active_profile_id and planning_missing and market_missing and cost_missing:
        status = "No Active Profile"
    elif planning_missing:
        status = "Needs Planning Inputs"
    elif market_missing and not cost_missing:
        status = "Needs Market Inputs"
    elif cost_missing and not market_missing:
        status = "Needs Cost Inputs"
    elif market_missing or cost_missing:
        status = "Partially Ready"
    else:
        status = "Ready"
    calculable = ["verified stories", "GFA", "approval path", "unpriced risks"]
    if not planning_missing:
        calculable.append("planning capacity")
    if not market_missing:
        calculable.append("NOI")
    if not cost_missing:
        calculable.append("total development cost")
    if not market_missing and not cost_missing:
        calculable.extend(["yield on cost", "value comparison"])
    blocked = []
    if planning_missing:
        blocked.append("unit estimate")
    if market_missing:
        blocked.append("NOI")
    if cost_missing:
        blocked.append("total development cost")
    if market_missing or cost_missing:
        blocked.append("value comparison")
    return AssumptionReadiness(
        status=status,
        active_profile_id=active_profile_id,
        planning_inputs_complete=not planning_missing,
        market_inputs_complete=not market_missing,
        cost_inputs_complete=not cost_missing,
        financial_inputs_complete=not market_missing and not cost_missing,
        required_missing_fields=[*planning_missing, *market_missing, *cost_missing],
        optional_missing_fields=optional_missing,
        calculable_outputs=calculable,
        blocked_outputs=list(dict.fromkeys(blocked)),
        warnings=list(profile_errors or []),
    )
