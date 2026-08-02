from __future__ import annotations

import pytest

from src.schemas.regulatory_currency import SectionCurrency
from src.schemas.uncodified_ordinances import ReconciliationResult
from src.uncodified_ordinances import parse_municode_uncodified_inventory
from src.ordinance_reconciliation import reconcile_zone


def test_incomplete_reconciliation_does_not_have_valid_as_of():
    inventory = parse_municode_uncodified_inventory(
        {"NewOrds": [{"Id": 1, "DocumentTitle": "A", "Description": "AN ORDINANCE AMENDING CHAPTER 345."}]},
        retrieved_at="2026-07-21T00:00:00Z",
        codified_snapshot_id="snapshot",
        codified_through="Ord",
    )
    result = reconcile_zone(inventory, zone="R-1")
    assert result.reconciliation_complete is False
    assert result.audit_as_of == "2026-07-21T00:00:00Z"
    assert result.valid_as_of is None


def test_complete_reconciliation_has_valid_as_of():
    inventory = parse_municode_uncodified_inventory(
        {"NewOrds": []},
        retrieved_at="2026-07-21T00:00:00Z",
        codified_snapshot_id="snapshot",
        codified_through="Ord",
    )
    result = reconcile_zone(inventory, zone="R-1", assertion_type="maximum_building_height")
    assert result.reconciliation_complete is True
    assert result.audit_as_of == "2026-07-21T00:00:00Z"
    assert result.valid_as_of == "2026-07-21T00:00:00Z"


def test_legacy_unresolved_valid_as_of_is_migrated_to_audit_as_of():
    result = ReconciliationResult.model_validate({
        "zone": "R-1",
        "valid_as_of": "2026-07-21T00:00:00Z",
        "source_snapshot_id": "snapshot",
        "reconciliation_complete": False,
    })
    assert result.valid_as_of is None
    assert result.audit_as_of == "2026-07-21T00:00:00Z"
    assert result.unresolved_diagnostics[0].diagnostic == "legacy_unresolved_valid_as_of_migrated"


def test_unresolved_section_currency_rejects_valid_as_of():
    with pytest.raises(ValueError, match="valid_as_of cannot be set"):
        SectionCurrency(
            section_id="s",
            currency_status="unresolved",
            source_locator="official",
            valid_as_of="2026-07-21T00:00:00Z",
        )
