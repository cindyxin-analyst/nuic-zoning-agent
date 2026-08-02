from __future__ import annotations

from pathlib import Path

from src.ordinance_reconciliation import reconcile_zone
from src.schemas.uncodified_ordinances import UncodifiedOrdinanceInventory


ROOT = Path(__file__).resolve().parents[1]


def test_real_26_014_records_definition_dependency_unknown_not_fake_terms():
    inventory = UncodifiedOrdinanceInventory.model_validate_json(
        (ROOT / "storage/extracted/jersey_city_uncodified_ordinances.json").read_text(encoding="utf-8")
    )
    ordinance = next(item for item in inventory.ordinances if item.ordinance_number == "26-014")
    assert "345-6" in ordinance.impact.affected_sections
    assert ordinance.impact.affected_definition_terms == []
    assert ordinance.impact.dependency_analysis_status.value == "unresolved"
    assert "definition_dependency_unresolved" in [
        reason.value for reason in ordinance.impact.unresolved_reasons
    ]


def test_current_assertion_reconciliation_reports_audit_time_not_valid_time_when_blocked():
    inventory = UncodifiedOrdinanceInventory.model_validate_json(
        (ROOT / "storage/extracted/jersey_city_uncodified_ordinances.json").read_text(encoding="utf-8")
    )
    result = reconcile_zone(inventory, zone="R-1", assertion_type="maximum_building_height")
    assert "1418901" in result.blocking_uncodified_ordinance_ids
    assert result.audit_as_of == inventory.inventory_retrieved_at
    assert result.valid_as_of is None
    assert result.dependency_results
