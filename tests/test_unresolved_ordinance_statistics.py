from __future__ import annotations

from pathlib import Path

from src.ordinance_reconciliation import summarize_inventory
from src.schemas.uncodified_ordinances import UncodifiedOrdinanceInventory


ROOT = Path(__file__).resolve().parents[1]


def test_inventory_summary_splits_total_and_chapter_345_unresolved_counts():
    inventory = UncodifiedOrdinanceInventory.model_validate_json(
        (ROOT / "storage/extracted/jersey_city_uncodified_ordinances.json").read_text(encoding="utf-8")
    )
    summary = summarize_inventory(inventory)
    assert summary.total_uncodified_ordinances == len(inventory.ordinances)
    assert summary.total_unresolved_ordinances >= summary.unresolved_chapter_345_ordinances
    assert summary.unresolved_ordinances == summary.total_unresolved_ordinances
    assert summary.chapter_345_candidates == len([
        item for item in inventory.ordinances
        if "345" in item.impact.affected_chapters or item.impact.affected_sections
    ])


def test_each_unresolved_diagnostic_has_reason_and_scope():
    inventory = UncodifiedOrdinanceInventory.model_validate_json(
        (ROOT / "storage/extracted/jersey_city_uncodified_ordinances.json").read_text(encoding="utf-8")
    )
    summary = summarize_inventory(inventory)
    assert summary.unresolved_diagnostics
    for diagnostic in summary.unresolved_diagnostics:
        assert diagnostic.unresolved_reasons
        assert diagnostic.ordinance_id
        assert diagnostic.ordinance_number
