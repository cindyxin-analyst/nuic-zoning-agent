from __future__ import annotations
from decimal import Decimal
from typing import Mapping
from src.financial.rounding import money, ratio

D = Decimal


def calculate_residential_rent_roll(unit_counts: Mapping[str, int], rent_by_unit_type: Mapping[str, Decimal]) -> tuple[Decimal | None, list[str]]:
    missing = [kind for kind, count in unit_counts.items() if count and kind not in rent_by_unit_type]
    if any(count < 0 for count in unit_counts.values()): raise ValueError("Unit counts cannot be negative")
    if missing: return None, [f"MISSING_RENT_INPUT:{kind}" for kind in missing]
    return money(sum(D(count) * rent_by_unit_type[kind] * D(12) for kind, count in unit_counts.items())), []


def calculate_gross_potential_income(*components: Decimal | None) -> Decimal | None:
    return None if not components or any(item is None for item in components) else money(sum(components, D(0)))


def calculate_vacancy_loss(residential_income: Decimal | None, residential_rate: Decimal | None, commercial_income: Decimal | None = None, commercial_rate: Decimal | None = None) -> Decimal | None:
    values = []
    if residential_income is not None:
        if residential_rate is None: return None
        values.append(residential_income * residential_rate)
    if commercial_income is not None:
        if commercial_rate is None: return None
        values.append(commercial_income * commercial_rate)
    return money(sum(values, D(0))) if values else None


def calculate_effective_gross_income(gpi: Decimal | None, vacancy_loss: Decimal | None) -> Decimal | None:
    return None if gpi is None or vacancy_loss is None else money(gpi - vacancy_loss)


def calculate_operating_expenses(egi: Decimal | None, expense_ratio: Decimal | None = None, *, units: int | None = None, per_unit_annual: Decimal | None = None) -> Decimal | None:
    if expense_ratio is not None and per_unit_annual is not None: raise ValueError("Conflicting operating expense bases")
    if expense_ratio is not None and egi is not None: return money(egi * expense_ratio)
    if per_unit_annual is not None and units is not None: return money(per_unit_annual * D(units))
    return None


def calculate_noi(egi, operating_expenses, management_fee=Decimal("0"), replacement_reserve=Decimal("0")):
    if egi is None or operating_expenses is None or management_fee is None or replacement_reserve is None: return None
    return money(egi - operating_expenses - management_fee - replacement_reserve)


def calculate_hard_cost(*, gross_area=None, rate_per_gross=None, residential_area=None, residential_rate=None, commercial_area=None, commercial_rate=None, parking_spaces=None, parking_rate=None, additions=()) -> Decimal | None:
    if rate_per_gross is not None and (residential_rate is not None or commercial_rate is not None):
        raise ValueError("CONFLICTING_COST_BASIS")
    pieces = []
    if rate_per_gross is not None:
        if gross_area is None: return None
        pieces.append(gross_area * rate_per_gross)
    else:
        if residential_area and residential_rate is None: return None
        if commercial_area and commercial_rate is None: return None
        if residential_area is not None and residential_rate is not None: pieces.append(residential_area * residential_rate)
        if commercial_area is not None and commercial_rate is not None: pieces.append(commercial_area * commercial_rate)
    if parking_spaces and parking_rate is None: return None
    if parking_spaces is not None and parking_rate is not None: pieces.append(D(parking_spaces) * parking_rate)
    pieces.extend(item for item in additions if item is not None)
    return money(sum(pieces, D(0))) if pieces else None


def calculate_soft_cost(base, rate): return None if base is None or rate is None else money(base * rate)
def calculate_contingency(base, rate): return None if base is None or rate is None else money(base * rate)
def calculate_financing_cost(base, rate): return None if base is None or rate is None else money(base * rate)


def calculate_total_development_cost(*components):
    return None if any(item is None for item in components) else money(sum(components, D(0)))


def calculate_yield_on_cost(noi, total_development_cost):
    if noi is None or total_development_cost is None or total_development_cost <= 0: return None
    return ratio(noi / total_development_cost)


def calculate_required_noi_for_target_yield(total_development_cost, target_yield):
    return None if total_development_cost is None or target_yield is None else money(total_development_cost * target_yield)


def calculate_required_rent_for_target_yield(required_noi, units, vacancy_rate, expense_ratio):
    if required_noi is None or not units or vacancy_rate is None or expense_ratio is None:
        return None
    retained = (D(1) - vacancy_rate) * (D(1) - expense_ratio)
    return None if retained <= 0 else money(required_noi / retained / D(units) / D(12))
