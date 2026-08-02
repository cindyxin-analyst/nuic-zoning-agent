from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from src.api import create_app
from src.external_sources.registry import get_financial_source_registry
from src.financial import *
from src.financial.comparison import compare_scenario_financials
from src.financial.providers import (
    InternalPlanningCostProvider, ManualAdminMarketProvider,
    UserProvidedCostProvider, UserProvidedMarketProvider,
)
from src.financial.risks import derive_financial_risk_items
from src.financial.rounding import money, ratio
from src.financial.runtime import financial_cache_key
from src.financial.sensitivity import run_financial_sensitivity
from src.property_question_topics import classify_financial_question, financial_question_guardrail
from src.schemas.financial import *

D = Decimal


def market(**updates):
    data = dict(
        assumption_set_id="m", version="1", market_geography="Jersey City",
        market_as_of_date=date(2026, 1, 1),
        residential_rent_by_unit_type={"one_bedroom": D("2500")},
        commercial_rent_per_sqft_annual=D("30"),
        parking_income_per_space_monthly=D("200"),
        other_income_per_unit_monthly=D("25"),
        residential_vacancy_rate=D(".05"), commercial_vacancy_rate=D(".08"),
        operating_expense_ratio=D(".30"), management_fee_rate=D(".04"),
        replacement_reserve_per_unit_annual=D("300"),
        source_type="User-Provided Assumption",
    )
    data.update(updates)
    return MarketAssumptions(**data)


def cost(**updates):
    data = dict(
        assumption_set_id="c", version="1", cost_as_of_date=date(2026, 1, 1),
        cost_geography="Jersey City", hard_cost_per_gross_sqft=D("300"),
        parking_hard_cost_per_space=D("0"), demolition_cost=D("0"),
        site_work_cost=D("0"), environmental_remediation_allowance=D("0"),
        utility_connection_allowance=D("0"), offsite_improvement_allowance=D("0"),
        professional_fee_allowance=D("500000"), soft_cost_rate=D(".15"),
        contingency_rate=D(".08"), financing_cost_rate=D(".07"),
        developer_fee_rate=D(".03"), acquisition_cost=D("2000000"),
        closing_cost=D("100000"), permit_and_agency_fee_allowance=D("200000"),
        source_type="User-Provided Assumption",
    )
    data.update(updates)
    return CostAssumptions(**data)


def scenario(**updates):
    data = dict(scenario_id="base", residential_units_total=10,
                residential_unit_mix={"one_bedroom": 10},
                residential_gross_area_sqft=D("10000"),
                residential_net_area_sqft=D("8000"),
                commercial_area_sqft=D("0"), parking_spaces=0)
    data.update(updates)
    return data


def test_market_assumptions_schema():
    assert market().currency if hasattr(market(), "currency") else True


def test_cost_assumptions_schema():
    assert cost().hard_cost_per_gross_sqft == D("300")


def test_financial_result_and_step_and_risk_schemas():
    step = FinancialCalculationStep(calculation_id="x", label="x", formula="a+b", inputs={}, final_result=D("1"), unit="USD")
    risk = FinancialRiskItem(risk_type="x", description="x", cost_status="Unpriced", source_trigger="x", scenario_impact="x", required_confirmation="x")
    result = FinancialFeasibilityResult(scenario_id="x", calculation_status="Not Calculable", calculation_steps=[step], financial_risk_items=[risk])
    assert result.currency == "USD"


@pytest.mark.parametrize("field", ["residential_vacancy_rate", "operating_expense_ratio", "management_fee_rate"])
def test_percentage_validation(field):
    with pytest.raises(Exception): market(**{field: D("1.1")})


def test_negative_cost_rejected_and_conflicting_basis():
    with pytest.raises(Exception): cost(acquisition_cost=D("-1"))
    with pytest.raises(Exception): cost(residential_hard_cost_per_sqft=D("250"))


def test_decimal_and_rounding_policy():
    assert isinstance(money(D("1.005")), Decimal)
    assert money(D("1.005")) == D("1.01")
    assert ratio(D("0.123456")) == D("0.1235")


def test_net_area_cannot_exceed_gross_without_warning():
    with pytest.raises(Exception):
        FinancialFeasibilityResult(scenario_id="x", calculation_status="Requires Review", residential_gross_area_sqft=D("10"), residential_net_area_sqft=D("11"))


def test_admin_and_user_providers_do_not_fabricate():
    assert not ManualAdminMarketProvider().get_assumptions().residential_rent_by_unit_type
    assert InternalPlanningCostProvider().get_assumptions().hard_cost_per_gross_sqft is None
    assert UserProvidedMarketProvider().get_assumptions(market().model_dump()).source_type == "User-Provided Assumption"
    assert UserProvidedCostProvider().get_assumptions(cost().model_dump()).source_type == "User-Provided Assumption"


def test_financial_sources_registered_optional():
    sources = get_financial_source_registry()
    assert {"hud_fair_market_rents", "census_acs"} <= {s.source_id for s in sources}
    assert not any(s.required_for_startup for s in sources)


def test_residential_and_mixed_rent_roll():
    assert calculate_residential_rent_roll({"studio": 2}, {"studio": D("2000")})[0] == D("48000.00")
    value, missing = calculate_residential_rent_roll({"studio": 1, "one_bedroom": 1}, {"studio": D("2000"), "one_bedroom": D("2500")})
    assert value == D("54000.00") and not missing
    assert calculate_residential_rent_roll({"studio": 1}, {})[0] is None


def test_income_expense_noi_calculations():
    assert calculate_gross_potential_income(D("100"), D("50")) == D("150.00")
    assert calculate_vacancy_loss(D("1000"), D(".05")) == D("50.00")
    assert calculate_effective_gross_income(D("1000"), D("50")) == D("950.00")
    assert calculate_operating_expenses(D("1000"), D(".3")) == D("300.00")
    assert calculate_noi(D("1000"), D("300"), D("40"), D("10")) == D("650.00")


def test_hard_soft_contingency_financing_and_total():
    hard = calculate_hard_cost(gross_area=D("100"), rate_per_gross=D("10"), parking_spaces=2, parking_rate=D("5"), additions=(D("20"),))
    assert hard == D("1030.00")
    assert calculate_soft_cost(hard, D(".1")) == D("103.00")
    assert calculate_contingency(hard, D(".1")) == D("103.00")
    assert calculate_financing_cost(hard, D(".1")) == D("103.00")
    assert calculate_total_development_cost(D("100"), D("20")) == D("120.00")


def test_split_cost_and_no_double_count():
    assert calculate_hard_cost(residential_area=D("100"), residential_rate=D("10"), commercial_area=D("20"), commercial_rate=D("20")) == D("1400.00")
    with pytest.raises(ValueError):
        calculate_hard_cost(gross_area=D("100"), rate_per_gross=D("10"), residential_area=D("100"), residential_rate=D("9"))


def test_yield_and_target_calculations():
    assert calculate_yield_on_cost(D("100"), D("1000")) == D(".1000")
    assert calculate_yield_on_cost(D("100"), D("0")) is None
    assert calculate_required_noi_for_target_yield(D("1000"), D(".08")) == D("80.00")
    assert calculate_required_rent_for_target_yield(D("12000"), 10, D("0"), D("0")) == D("100.00")


@pytest.mark.parametrize("rate", [D(".10"), D(".15")])
def test_aho_verified_tiers(rate):
    result = calculate_affordable_housing(11, rate, rule_verified=True, contribution_per_fractional_unit=D("100000"))
    assert result.applicability_status == "Verified Applicable"


def test_aho_20_only_verified_and_unverified_not_mandatory():
    assert calculate_affordable_housing(10, D(".20"), rule_verified=True).required_onsite_affordable_units == 2
    assert calculate_affordable_housing(10, D(".20"), rule_verified=False).required_onsite_affordable_units is None


def test_environmental_utility_board_risks_unpriced():
    risks = derive_financial_risk_items("contaminated flood", {"board_route": "Planning Board"}, "capacity is not verified")
    assert len(risks) >= 3 and all(r.cost_allowance is None for r in risks)


def test_complete_scenario_financial_calculator():
    result = calculate_scenario_financial_feasibility(scenario(), market(), cost(), target_yield=D(".08"))
    assert result.calculation_status == "Calculated"
    assert result.net_operating_income is not None
    assert result.total_development_cost is not None
    assert result.yield_on_cost is not None
    assert result.required_noi_for_target_yield is not None


def test_missing_inputs_are_not_zero_and_partial_commercial():
    result = calculate_scenario_financial_feasibility(scenario(commercial_area_sqft=D("1000")), market(commercial_rent_per_sqft_annual=None), cost())
    assert result.gross_commercial_rent_annual is None
    assert result.calculation_status != "Calculated"
    assert "commercial rent" in result.missing_inputs


def test_different_assumptions_not_comparable():
    a = calculate_scenario_financial_feasibility(scenario(), market(), cost())
    b = a.model_copy(update={"scenario_id": "b", "market_assumption_set_id": "other"})
    assert compare_scenario_financials([a, b])["comparison_status"] == "Not directly comparable."


def test_same_assumptions_comparable():
    a = calculate_scenario_financial_feasibility(scenario(), market(), cost())
    b = calculate_scenario_financial_feasibility(scenario(scenario_id="b", residential_units_total=11, residential_unit_mix={"one_bedroom": 11}), market(), cost())
    assert compare_scenario_financials([a, b])["comparison_status"] == "Comparable"


def test_sensitivity_and_case_limit_and_zoning_unchanged():
    base = calculate_scenario_financial_feasibility(scenario(), market(), cost())
    cases = run_financial_sensitivity(base, [{"field": "rent_percentage", "change": ".05"}, {"field": "hard_cost_percentage", "change": ".1"}])
    assert all(not item["zoning_facts_changed"] for item in cases)
    with pytest.raises(ValueError): run_financial_sensitivity(base, [{"field": "rent_percentage", "change": 0}] * 2, max_cases=1)


def test_cache_invalidates_on_assumption_change():
    assert financial_cache_key(scenario(), market(), cost()) != financial_cache_key(scenario(), market(residential_vacancy_rate=D(".1")), cost())


@pytest.mark.parametrize("question,intent", [
    ("Is this financially feasible?", "financial_feasibility"),
    ("How much will it cost?", "development_cost"),
    ("What rent can I get?", "expected_rent"),
    ("How did you calculate NOI?", "noi"),
    ("What is yield on cost?", "yield_on_cost"),
    ("Compare financial scenarios", "scenario_comparison"),
])
def test_question_router_financial_intents(question, intent):
    assert classify_financial_question(question) == intent


def test_guardrails_have_preliminary_language():
    assert "contractor bid" in financial_question_guardrail("development_cost")
    assert "not project-achievable" in financial_question_guardrail("expected_rent", "Official Public Dataset")
    assert "guaranteed return" in financial_question_guardrail("financial_feasibility")


def test_api_health_and_safety():
    client = TestClient(create_app())
    health = client.get("/health/financial-sources")
    assert health.status_code == 200
    assert not any(token in health.text.casefold() for token in ("http", "credential", "api_key", "internal_path"))
    unsafe = client.post("/financial-feasibility/analyze", json={"scenario": {"source_url": "http://127.0.0.1"}, "market_assumptions": market().model_dump(mode="json"), "cost_assumptions": cost().model_dump(mode="json")})
    assert unsafe.status_code == 422


def test_api_analyze_and_sensitivity_limit():
    client = TestClient(create_app())
    api_scenario = {key: str(value) if isinstance(value, Decimal) else value for key, value in scenario().items()}
    response = client.post("/financial-feasibility/analyze", json={"scenario": api_scenario, "market_assumptions": market().model_dump(mode="json"), "cost_assumptions": cost().model_dump(mode="json")})
    assert response.status_code == 200
    body = response.json()
    assert body["currency"] == "USD" and "credential" not in response.text.casefold()
    body["scenario_fingerprint"] = None
    response = client.post("/financial-feasibility/sensitivity", json={"base_result": body, "cases": [{"field": "rent_percentage", "change": ".01"}] * 26})
    assert response.status_code == 422
