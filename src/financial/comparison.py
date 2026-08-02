from __future__ import annotations
from decimal import Decimal
from src.schemas.financial import FinancialFeasibilityResult


def compare_scenario_financials(scenario_results: list[FinancialFeasibilityResult]) -> dict:
    if len(scenario_results) < 2:
        return {"comparison_status": "Not Calculable", "reason": "At least two scenarios are required."}
    basis = {
        (r.market_assumption_set_id, r.market_assumption_version, r.cost_assumption_set_id,
         r.cost_assumption_version, r.currency, r.calculation_version)
        for r in scenario_results
    }
    if len(basis) != 1:
        return {"comparison_status": "Not directly comparable.", "reason": "Assumption sets, versions, currency, or calculation versions differ."}
    base = scenario_results[0]
    def delta(item, field):
        a, b = getattr(base, field), getattr(item, field)
        return None if a is None or b is None else b - a
    return {
        "comparison_status": "Comparable",
        "base_scenario_id": base.scenario_id,
        "scenarios": [{
            "scenario_id": item.scenario_id,
            "total_units_difference": delta(item, "residential_units_total"),
            "gfa_difference": delta(item, "residential_gross_area_sqft"),
            "noi_difference": delta(item, "net_operating_income"),
            "tdc_difference": delta(item, "total_development_cost"),
            "yield_difference": delta(item, "yield_on_cost"),
            "unpriced_risk_difference": sum(r.cost_status == "Unpriced" for r in item.financial_risk_items) - sum(r.cost_status == "Unpriced" for r in base.financial_risk_items),
            "missing_input_difference": len(item.missing_inputs) - len(base.missing_inputs),
        } for item in scenario_results[1:]],
    }
