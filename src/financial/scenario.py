from __future__ import annotations
import hashlib, json
from decimal import Decimal
from typing import Any

from src.approval_path.common import value
from src.financial.calculations import *
from src.financial.risks import derive_financial_risk_items
from src.financial.rounding import money
from src.schemas.financial import (
    AffordableHousingResult, CostAssumptions, FinancialCalculationStep,
    FinancialFeasibilityResult, MarketAssumptions,
)

D = Decimal


def _v(obj: Any, *names):
    direct = value(obj, *names)
    if direct is not None: return direct
    calculations = value(obj, "calculations", default={}) or {}
    for name in names:
        item = calculations.get(name) if isinstance(calculations, dict) else None
        if item is not None:
            return value(item, "raw_value", "value", "final_value")
    return None


def _decimal(value): return None if value is None else D(str(value))
def _fingerprint(item): return hashlib.sha256(json.dumps(item.model_dump(mode="json") if hasattr(item, "model_dump") else item, sort_keys=True, default=str).encode()).hexdigest()


def calculate_scenario_financial_feasibility(
    scenario, market_assumptions: MarketAssumptions, cost_assumptions: CostAssumptions,
    affordable_housing_result: AffordableHousingResult | None = None,
    environmental_constraints=None, approval_path=None, *, target_yield: Decimal | None = None,
    utility_review=None,
) -> FinancialFeasibilityResult:
    scenario_id = str(_v(scenario, "scenario_id", "option_id") or "scenario")
    units = _v(scenario, "residential_units_total", "unit_count", "estimated_units")
    unit_mix = _v(scenario, "residential_unit_mix", "unit_mix") or {}
    gross = _decimal(_v(scenario, "residential_gross_area_sqft", "gross_floor_area_sqft", "gross_floor_area"))
    net = _decimal(_v(scenario, "residential_net_area_sqft", "net_residential_area_sqft", "net_residential_area"))
    commercial = _decimal(_v(scenario, "commercial_area_sqft", "ground_floor_nonresidential_sqft")) or D(0)
    parking = _v(scenario, "parking_spaces", "required_parking")
    missing, steps = [], []
    residential_income = None
    if unit_mix:
        if units is not None and sum(unit_mix.values()) != int(units):
            return FinancialFeasibilityResult(scenario_id=scenario_id, calculation_status="Conflicting Inputs", missing_inputs=["unit mix does not match scenario total"], residential_units_total=units, residential_unit_mix=unit_mix)
        residential_income, rent_missing = calculate_residential_rent_roll(unit_mix, market_assumptions.residential_rent_by_unit_type)
        missing.extend(rent_missing)
    elif units is not None and market_assumptions.average_residential_rent_monthly is not None:
        residential_income = money(D(units) * market_assumptions.average_residential_rent_monthly * D(12))
    else:
        missing.append("UNIT_MIX_INCOMPLETE" if units is not None else "residential unit count")
    if residential_income is not None:
        steps.append(FinancialCalculationStep(calculation_id="gross_residential_rent", label="Gross residential rent", formula="sum(unit count × monthly rent × 12)", inputs={"units": units}, final_result=residential_income, unit="USD/year", input_sources=[market_assumptions.assumption_set_id]))
    commercial_income = None
    if commercial > 0:
        if market_assumptions.commercial_rent_per_sqft_annual is None: missing.append("commercial rent")
        else: commercial_income = money(commercial * market_assumptions.commercial_rent_per_sqft_annual)
    else: commercial_income = D("0.00")
    parking_income = D("0.00") if not parking else (
        None if market_assumptions.parking_income_per_space_monthly is None
        else money(D(parking) * market_assumptions.parking_income_per_space_monthly * 12)
    )
    if parking and parking_income is None: missing.append("parking income")
    other_income = None if units is None or market_assumptions.other_income_per_unit_monthly is None else money(D(units) * market_assumptions.other_income_per_unit_monthly * 12)
    income_components = [residential_income, commercial_income, parking_income]
    if market_assumptions.other_income_per_unit_monthly is not None: income_components.append(other_income)
    gpi = calculate_gross_potential_income(*income_components)
    vacancy = calculate_vacancy_loss(residential_income, market_assumptions.residential_vacancy_rate, commercial_income if commercial > 0 else None, market_assumptions.commercial_vacancy_rate)
    egi = calculate_effective_gross_income(gpi, vacancy)
    opex = calculate_operating_expenses(egi, market_assumptions.operating_expense_ratio, units=units, per_unit_annual=market_assumptions.operating_expense_per_unit_annual)
    management = None if egi is None or market_assumptions.management_fee_rate is None else money(egi * market_assumptions.management_fee_rate)
    reserve = None if units is None or market_assumptions.replacement_reserve_per_unit_annual is None else money(D(units) * market_assumptions.replacement_reserve_per_unit_annual)
    noi = calculate_noi(egi, opex, management, reserve)
    additions = [getattr(cost_assumptions, name) for name in (
        "demolition_cost", "site_work_cost", "environmental_remediation_allowance",
        "utility_connection_allowance", "offsite_improvement_allowance",
    ) if getattr(cost_assumptions, name) is not None]
    hard = calculate_hard_cost(
        gross_area=(gross or D(0)) + commercial, rate_per_gross=cost_assumptions.hard_cost_per_gross_sqft,
        residential_area=gross, residential_rate=cost_assumptions.residential_hard_cost_per_sqft,
        commercial_area=commercial, commercial_rate=cost_assumptions.commercial_hard_cost_per_sqft,
        parking_spaces=parking, parking_rate=cost_assumptions.parking_hard_cost_per_space,
        additions=additions,
    )
    soft = calculate_soft_cost(hard, cost_assumptions.soft_cost_rate)
    contingency = calculate_contingency(hard, cost_assumptions.contingency_rate)
    financing_base = None if hard is None or soft is None or contingency is None else hard + soft + contingency
    financing = calculate_financing_cost(financing_base, cost_assumptions.financing_cost_rate)
    developer_fee = calculate_soft_cost(financing_base, cost_assumptions.developer_fee_rate) if cost_assumptions.developer_fee_rate is not None else D("0.00")
    fixed_names = ("professional_fee_allowance", "acquisition_cost", "closing_cost", "permit_and_agency_fee_allowance")
    fixed = [getattr(cost_assumptions, name) for name in fixed_names]
    if hard is None: missing.append("MISSING_COST_INPUT:hard cost")
    for name, item in zip(fixed_names, fixed):
        if item is None: missing.append(f"MISSING_COST_INPUT:{name}")
    if soft is None: missing.append("MISSING_COST_INPUT:soft cost rate")
    if contingency is None: missing.append("MISSING_COST_INPUT:contingency rate")
    if financing is None: missing.append("MISSING_COST_INPUT:financing cost rate")
    tdc = calculate_total_development_cost(hard, soft, contingency, financing, developer_fee, *fixed)
    yoc = calculate_yield_on_cost(noi, tdc)
    required_noi = calculate_required_noi_for_target_yield(tdc, target_yield)
    required_rent = calculate_required_rent_for_target_yield(required_noi, units, market_assumptions.residential_vacancy_rate, market_assumptions.operating_expense_ratio)
    risks = derive_financial_risk_items(environmental_constraints, approval_path, utility_review)
    for calc_id, label, formula, inputs, result, unit in (
        ("vacancy", "Vacancy loss", "residential income × residential vacancy rate + commercial income × commercial vacancy rate", {"gross_residential_rent": residential_income, "residential_vacancy_rate": market_assumptions.residential_vacancy_rate}, vacancy, "USD/year"),
        ("effective_gross_income", "Effective gross income", "gross potential income − vacancy loss", {"gross_potential_income": gpi, "vacancy_loss": vacancy}, egi, "USD/year"),
        ("noi", "Net operating income", "effective gross income − operating expenses − management fee − replacement reserve", {"effective_gross_income": egi, "operating_expenses": opex, "management_fee": management, "replacement_reserve": reserve}, noi, "USD/year"),
        ("hard_cost", "Hard cost", "applicable area × applicable hard-cost rate + separately identified allowances", {"gross_area": gross, "commercial_area": commercial}, hard, "USD"),
        ("total_development_cost", "Total development cost", "hard cost + soft cost + contingency + financing + developer fee + fixed identified costs", {"hard_cost": hard, "soft_cost": soft, "contingency": contingency, "financing_cost": financing}, tdc, "USD"),
        ("yield", "Yield on cost", "NOI ÷ total development cost", {"noi": noi, "total_development_cost": tdc}, yoc, "ratio"),
    ):
        steps.append(FinancialCalculationStep(
            calculation_id=calc_id, label=label, formula=formula, inputs=inputs,
            final_result=result, unit=unit,
            input_sources=[market_assumptions.assumption_set_id, cost_assumptions.assumption_set_id],
            warnings=[] if result is not None else ["Calculation is not available because one or more required inputs are missing."],
        ))
    income_complete = noi is not None
    cost_complete = tdc is not None
    status = "Calculated" if income_complete and cost_complete else "Partially Calculated" if income_complete or cost_complete or residential_income is not None else ("Missing Market Inputs" if any("RENT" in x or "rent" in x for x in missing) else "Missing Cost Inputs")
    warnings = ["Preliminary planning-level financial feasibility; not an appraisal, contractor estimate, financing commitment, or investment recommendation."]
    if text := value(approval_path, "project_path_type"):
        if "upside" in scenario_id.casefold() or "approval" in str(text).casefold():
            warnings.append("Approval-dependent financial case; unapproved area is not assured income.")
    return FinancialFeasibilityResult(
        scenario_id=scenario_id, calculation_status=status,
        scenario_fingerprint=_fingerprint(scenario), residential_units_total=units,
        residential_unit_mix=unit_mix, residential_gross_area_sqft=gross,
        residential_net_area_sqft=net, commercial_area_sqft=commercial,
        parking_spaces=parking, gross_residential_rent_annual=residential_income,
        gross_commercial_rent_annual=commercial_income, parking_income_annual=parking_income,
        other_income_annual=other_income, gross_potential_income=gpi, vacancy_loss=vacancy,
        effective_gross_income=egi, operating_expenses=opex, management_fee=management,
        replacement_reserve=reserve, net_operating_income=noi, hard_cost=hard,
        soft_cost=soft, contingency=contingency, financing_cost=financing,
        developer_fee=developer_fee, acquisition_cost=cost_assumptions.acquisition_cost,
        total_development_cost=tdc,
        cost_per_unit=money(tdc / D(units)) if tdc is not None and units else None,
        cost_per_gross_sqft=money(tdc / ((gross or D(0)) + commercial)) if tdc is not None and ((gross or D(0)) + commercial) > 0 else None,
        noi_per_unit=money(noi / D(units)) if noi is not None and units else None,
        yield_on_cost=yoc, required_noi_for_target_yield=required_noi,
        required_average_rent_for_target_yield=required_rent,
        market_assumption_set_id=market_assumptions.assumption_set_id,
        market_assumption_version=market_assumptions.version,
        cost_assumption_set_id=cost_assumptions.assumption_set_id,
        cost_assumption_version=cost_assumptions.version,
        affordable_housing_result=affordable_housing_result,
        financial_risk_items=risks, calculation_steps=steps, missing_inputs=list(dict.fromkeys(missing)),
        warnings=warnings, source_citations=[*market_assumptions.source_citations, *cost_assumptions.source_citations],
        data_quality_notes=["Public benchmarks are regional references, not parcel-level achievable rent verification."] if market_assumptions.source_type == "Official Public Dataset" else [],
    )
