from decimal import Decimal, ROUND_HALF_UP

CURRENCY_QUANTUM = Decimal("0.01")
RATIO_QUANTUM = Decimal("0.0001")


def money(value: Decimal) -> Decimal:
    return value.quantize(CURRENCY_QUANTUM, rounding=ROUND_HALF_UP)


def ratio(value: Decimal) -> Decimal:
    return value.quantize(RATIO_QUANTUM, rounding=ROUND_HALF_UP)


def per_unit(value: Decimal) -> Decimal:
    return money(value)
