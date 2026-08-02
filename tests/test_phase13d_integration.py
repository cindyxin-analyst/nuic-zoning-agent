from __future__ import annotations

import json
from pathlib import Path

from src.document_resolver import load_registry
from src.schemas.uncodified_ordinances import UncodifiedOrdinanceInventory


ROOT = Path(__file__).resolve().parents[1]


def test_real_uncodified_inventory_artifact_records_chapter_345_and_snapshot():
    inventory = UncodifiedOrdinanceInventory.model_validate_json(
        (ROOT / "storage/extracted/jersey_city_uncodified_ordinances.json").read_text(encoding="utf-8")
    )
    assert inventory.source_snapshot_id.startswith("municode-16093-")
    assert len(inventory.ordinances) >= 1
    chapter_345 = [
        item for item in inventory.ordinances
        if item.impact.affected_chapters == ["345"] or item.impact.affected_sections
    ]
    assert chapter_345
    assert any(item.ordinance_number == "26-014" for item in chapter_345)


def test_real_r1_r3_reconciliation_is_explicitly_unresolved_not_promoted():
    reconciliation = json.loads(
        (ROOT / "data/production_audit_fixtures/uncodified_reconciliation.json").read_text(encoding="utf-8")
    )
    assert reconciliation["R-1"]["reconciliation_complete"] is False
    assert reconciliation["R-3"]["reconciliation_complete"] is False
    assert "1418901" in reconciliation["R-1"]["relevant_uncodified_ordinance_ids"]
    assert "1418901" in reconciliation["R-3"]["relevant_uncodified_ordinance_ids"]


def test_registry_section_currency_keeps_r1_r3_unresolved_until_reconciled():
    ldo = load_registry()["documents"]["jersey_city_ldo"]
    section_currency = ldo["section_currency"]
    assert section_currency["CH345ZO_ARTVZODEST_S345-41NEHODI"]["currency_status"] == "unresolved"
    assert section_currency["CH345ZO_ARTVZODEST_S345-43MUITMSEDI"]["currency_status"] == "unresolved"
