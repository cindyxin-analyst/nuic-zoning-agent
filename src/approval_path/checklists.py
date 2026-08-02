from __future__ import annotations
from typing import Any
from src.approval_path.common import text_contains, value


def derive_required_professionals(scenario, approval_path, environmental_constraints, building_code_screening):
    professionals = list(getattr(approval_path, "required_professionals", []) or [])
    if getattr(approval_path, "board_route", None): professionals.append("land-use attorney")
    if text_contains(scenario, ("subdivision",)): professionals.append("surveyor")
    if text_contains(environmental_constraints, ("contaminat", "flood", "wetland", "environmental")): professionals.append("environmental consultant")
    if text_contains(environmental_constraints, ("historic",)): professionals.append("historic preservation specialist")
    if getattr(building_code_screening, "sprinkler_likely_required", None): professionals.append("fire-protection engineer")
    return list(dict.fromkeys(professionals))


def derive_missing_project_information(property_context, scenario, utility_review, building_code_screening, approval_path):
    missing = list(getattr(building_code_screening, "missing_inputs", []) or [])
    if value(property_context, "survey_verified", "has_signed_sealed_survey") is not True:
        missing.append("signed and sealed survey")
    for label, names in (
        ("current utility connection details", ("utility_connection_details",)),
        ("fixture count", ("fixture_count",)),
        ("water demand", ("water_demand",)),
        ("sewer flow", ("sewer_flow",)),
    ):
        if value(scenario, *names) is None: missing.append(label)
    if text_contains(scenario, ("subdivision",)) and value(property_context, "lot_width_ft") is None:
        missing.append("verified lot width")
    return list(dict.fromkeys(missing))
