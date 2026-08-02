from __future__ import annotations

import pytest

from src.regulatory_currency import current_rule_eligible
from src.schemas.regulatory_currency import RegulatoryCurrencyRecord, RegulatoryCurrencyStatus, SectionCurrency
from src.validation.rules import validate_document_effective_date
from tests.phase11_helpers import valid_context


def _snapshot(status="current_official_snapshot"):
    return {
        "source_retrieved_at": "2026-07-21T14:49:13Z",
        "source_version": "Supplement 52",
        "currency_basis": "Official current-code snapshot metadata",
        "currency_status": status,
        "verification_status": "verified_official_snapshot",
        "verification_sources": [{
            "source_title": "Official code", "source_url": "https://official.example/code",
            "source_locator": "product 16093", "content_hash": "abc",
        }],
    }


def test_currency_statuses_are_controlled_and_verified_current_requires_basis():
    assert RegulatoryCurrencyRecord.model_validate(_snapshot()).currency_status is RegulatoryCurrencyStatus.CURRENT_OFFICIAL_SNAPSHOT
    invalid = _snapshot("verified_current"); invalid["currency_basis"] = None
    with pytest.raises(ValueError): RegulatoryCurrencyRecord.model_validate(invalid)


def test_snapshot_is_not_claimed_as_precise_codified_through():
    record = RegulatoryCurrencyRecord.model_validate(_snapshot())
    assert record.codified_through is None
    assert current_rule_eligible(record) == (True, "current_official_snapshot")


def test_section_currency_can_override_document_default():
    section = SectionCurrency(section_id="s", currency_status="superseded", source_locator="official:s")
    assert current_rule_eligible(_snapshot(), section_currency=section)[0] is False


def test_phase11_accepts_validated_currency_snapshot_without_fake_effective_date():
    context = valid_context()
    context.regulatory_documents[0].effective_date = None
    context.regulatory_documents[0].currency = _snapshot()
    check = validate_document_effective_date(context)
    assert check.passed
    assert check.metadata["accepted_date_fields"]["official_doc"] == "currency:current_official_snapshot"
