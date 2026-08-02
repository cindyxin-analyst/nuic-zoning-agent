from __future__ import annotations
from decimal import Decimal
from typing import Any
from src.financial.rounding import money, ratio
from src.schemas.financial import FinancialFeasibilityResult

ALLOWED = {"rent_percentage", "hard_cost_percentage", "vacancy_change", "operating_expense_ratio_change", "unit_count_change", "planning_efficiency_change"}


def run_financial_sensitivity(base_result: FinancialFeasibilityResult, sensitivity_inputs: list[dict] | dict, *, max_cases=25) -> list[dict]:
    cases = sensitivity_inputs if isinstance(sensitivity_inputs, list) else [sensitivity_inputs]
    if len(cases) > max_cases: raise ValueError("Sensitivity case limit exceeded")
    output = []
    for case in cases:
        if set(case) != {"field", "change"} or case["field"] not in ALLOWED:
            raise ValueError("Unsupported sensitivity field")
        change = Decimal(str(case["change"]))
        if abs(change) > Decimal("1"): raise ValueError("Sensitivity change outside allowed range")
        updated = base_result.model_copy(deep=True)
        field = case["field"]
        if field == "rent_percentage":
            for name in ("gross_residential_rent_annual", "gross_commercial_rent_annual", "gross_potential_income", "effective_gross_income", "net_operating_income"):
                current = getattr(updated, name)
                if current is not None: setattr(updated, name, money(current * (Decimal(1) + change)))
        elif field == "hard_cost_percentage" and updated.hard_cost is not None:
            difference = money(updated.hard_cost * change)
            updated.hard_cost = money(updated.hard_cost + difference)
            if updated.total_development_cost is not None: updated.total_development_cost = money(updated.total_development_cost + difference)
        elif field == "vacancy_change" and updated.vacancy_loss is not None and updated.gross_potential_income is not None:
            delta_loss = money(updated.gross_potential_income * change)
            updated.vacancy_loss = money(updated.vacancy_loss + delta_loss)
            if updated.effective_gross_income is not None: updated.effective_gross_income = money(updated.effective_gross_income - delta_loss)
            if updated.net_operating_income is not None: updated.net_operating_income = money(updated.net_operating_income - delta_loss)
        elif field == "unit_count_change" and updated.residential_units_total is not None:
            updated.residential_units_total = max(0, updated.residential_units_total + int(change))
        updated.yield_on_cost = None if updated.net_operating_income is None or not updated.total_development_cost else ratio(updated.net_operating_income / updated.total_development_cost)
        output.append({
            "changed_assumption": field, "change": change,
            "base_result": {"noi": base_result.net_operating_income, "tdc": base_result.total_development_cost, "yield": base_result.yield_on_cost},
            "sensitivity_result": {"noi": updated.net_operating_income, "tdc": updated.total_development_cost, "yield": updated.yield_on_cost},
            "delta": {"noi": None if base_result.net_operating_income is None or updated.net_operating_income is None else updated.net_operating_income - base_result.net_operating_income},
            "zoning_facts_changed": False,
        })
    return output
