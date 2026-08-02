from __future__ import annotations

import pytest

from src.ordinance_reconciliation import build_section_currency, reconcile_zone
from src.schemas.regulatory_currency import RegulatoryCurrencyStatus, SectionCurrency
from src.uncodified_ordinances import parse_municode_uncodified_inventory


def test_unresolved_ordinance_blocks_section_status_promotion():
    inventory = parse_municode_uncodified_inventory(
        {"NewOrds": [{
            "Id": 1,
            "Title": "Ord",
            "DocumentTitle": "Ord",
            "Description": "AN ORDINANCE AMENDING CHAPTER 345.",
            "AmendedSections": [],
        }]},
        retrieved_at="2026-07-21T00:00:00Z",
        codified_snapshot_id="snapshot",
        codified_through="Ord 25-054",
    )
    reconciliation = reconcile_zone(inventory, zone="R-1")
    currency = build_section_currency(
        section_id="CH345ZO_ARTVZODEST_S345-41NEHODI",
        source_locator="official",
        inventory=inventory,
        reconciliation=reconciliation,
        base_snapshot_id="snapshot",
    )
    assert currency.currency_status is RegulatoryCurrencyStatus.UNRESOLVED
    assert currency.reconciliation_complete is False


def test_verified_current_as_of_requires_temporal_metadata_and_complete_reconciliation():
    with pytest.raises(ValueError):
        SectionCurrency(
            section_id="s",
            currency_status="verified_current_as_of",
            source_locator="official",
            reconciliation_complete=False,
        )
