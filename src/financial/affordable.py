from decimal import Decimal
from src.calculations.affordable_housing import calculate_aho_obligation
from src.financial.rounding import money
from src.schemas.financial import AffordableHousingResult


def calculate_affordable_housing(
    total_units: int, set_aside_rate: Decimal, *, rule_verified: bool,
    contribution_per_fractional_unit: Decimal | None = None,
    program="Affordable Housing Overlay", restricted_rent_inputs=None,
    market_rent_inputs=None, bedroom_distribution=None,
) -> AffordableHousingResult:
    if not rule_verified:
        return AffordableHousingResult(
            applicability_status="Requires Review", total_units=total_units,
            warnings=["Affordable housing applicability requires review."],
            missing_inputs=["verified current applicable affordable-housing rule"],
        )
    if set_aside_rate not in {Decimal("0.10"), Decimal("0.15"), Decimal("0.20")}:
        raise ValueError("Unsupported set-aside tier")
    rate = contribution_per_fractional_unit or Decimal("0")
    calc = calculate_aho_obligation(total_units, set_aside_rate, contribution_per_fractional_unit=rate)
    fraction = calc.raw_affordable_units - int(calc.raw_affordable_units)
    result = AffordableHousingResult(
        applicability_status="Verified Applicable", applicable_program=program,
        total_units=total_units, set_aside_rate=set_aside_rate,
        raw_set_aside_units=calc.raw_affordable_units,
        required_onsite_affordable_units=calc.onsite_affordable_units,
        fractional_unit=fraction,
        contribution_rate_per_fractional_unit=contribution_per_fractional_unit,
        estimated_contribution=calc.trust_fund_contribution if contribution_per_fractional_unit is not None else None,
        rounding_rule="Nearest tenth; fraction below 0.5 uses verified contribution formula, otherwise rounds onsite units up.",
        bedroom_distribution=bedroom_distribution or {},
        restricted_rent_inputs=restricted_rent_inputs or {},
    )
    if result.required_onsite_affordable_units and not restricted_rent_inputs:
        result.missing_inputs.append("restricted rent input")
        result.warnings.append("Restricted rent input required.")
    if restricted_rent_inputs and market_rent_inputs and bedroom_distribution:
        affordable = money(sum(Decimal(count) * restricted_rent_inputs[k] * 12 for k, count in bedroom_distribution.items() if k in restricted_rent_inputs))
        market = money(sum(Decimal(count) * market_rent_inputs[k] * 12 for k, count in bedroom_distribution.items() if k in market_rent_inputs))
        result.restricted_gross_rent = affordable
        result.market_rate_gross_rent = market
        result.estimated_affordability_revenue_delta = money(market - affordable)
    return result
