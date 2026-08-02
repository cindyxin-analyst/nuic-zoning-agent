from __future__ import annotations

from typing import Any

from src.schemas.regulatory_currency import (
    RegulatoryCurrencyRecord, RegulatoryCurrencyStatus, SectionCurrency,
)


def validate_currency_record(value: dict[str, Any] | RegulatoryCurrencyRecord) -> RegulatoryCurrencyRecord:
    return value if isinstance(value, RegulatoryCurrencyRecord) else RegulatoryCurrencyRecord.model_validate(value)


def current_rule_eligible(
    currency: dict[str, Any] | RegulatoryCurrencyRecord | None,
    *, section_currency: SectionCurrency | None = None,
) -> tuple[bool, str]:
    if section_currency is not None:
        status = section_currency.currency_status
    elif currency is None:
        return False, "currency_metadata_missing"
    else:
        status = validate_currency_record(currency).currency_status
    if status in {
        RegulatoryCurrencyStatus.VERIFIED_CURRENT,
        RegulatoryCurrencyStatus.VERIFIED_CURRENT_AS_OF,
        RegulatoryCurrencyStatus.VERIFIED_CODIFIED_SNAPSHOT,
        RegulatoryCurrencyStatus.CURRENT_OFFICIAL_SNAPSHOT,
        RegulatoryCurrencyStatus.VERIFIED_AS_OF_DATE,
    }:
        return True, status.value
    return False, f"currency_not_current:{status.value}"
