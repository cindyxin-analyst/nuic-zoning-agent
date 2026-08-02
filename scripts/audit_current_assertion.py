from __future__ import annotations

import json
import sys
from pathlib import Path

from src.ordinance_reconciliation import reconcile_zone, summarize_inventory
from src.schemas.uncodified_ordinances import UncodifiedOrdinanceInventory


INVENTORY_PATH = Path("storage/extracted/jersey_city_uncodified_ordinances.json")
PHASE13C_FIXTURE = Path("data/production_audit_fixtures/phase13c_addresses.json")


def _zone_for_address(address: str) -> str | None:
    fixtures = json.loads(PHASE13C_FIXTURE.read_text(encoding="utf-8"))["cases"]
    normalized = address.lower()
    for item in fixtures.values():
        if item.get("input_address", "").lower() == normalized:
            return item.get("base_zone")
    return None


def _assertion_type_for_question(question: str) -> str:
    lower = question.lower()
    if "height" in lower:
        return "maximum_building_height"
    if "restaurant" in lower:
        return "restaurant_use_permission"
    if "use" in lower or "permitted" in lower:
        return "permitted_principal_use"
    if "parking" in lower:
        return "parking_requirement"
    return "unknown"


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit('usage: python -m scripts.audit_current_assertion "ADDRESS" "QUESTION"')
    address, question = sys.argv[1], sys.argv[2]
    zone = _zone_for_address(address)
    assertion_type = _assertion_type_for_question(question)
    inventory = UncodifiedOrdinanceInventory.model_validate_json(INVENTORY_PATH.read_text(encoding="utf-8"))
    result = (
        reconcile_zone(inventory, zone=zone, assertion_type=assertion_type)
        if zone in {"R-1", "R-3"}
        else None
    )
    summary = summarize_inventory(inventory)
    print("address:", address)
    print("zone:", zone)
    print("question:", question)
    print("assertion_type:", assertion_type)
    print("applicable documents:", "jersey_city_ldo" if zone else None)
    print("sections:", "§345-41" if zone == "R-1" else "§345-43" if zone == "R-3" else None)
    print("codified snapshot:", inventory.codified_snapshot_id)
    print("total_uncodified_ordinances:", summary.total_uncodified_ordinances)
    print("total_unresolved_ordinances:", summary.total_unresolved_ordinances)
    print("chapter_345_candidates:", summary.chapter_345_candidates)
    print("unresolved_chapter_345_ordinances:", summary.unresolved_chapter_345_ordinances)
    print("amendments checked:", "registered amendments only")
    print("audit_as_of:", result.audit_as_of if result else None)
    print("valid_as_of:", result.valid_as_of if result else None)
    print("reconciliation_complete:", result.reconciliation_complete if result else False)
    print("currency status:", "verified_current_as_of" if result and result.reconciliation_complete else "unresolved")
    print("source snapshot ID:", inventory.source_snapshot_id)
    print("considered_uncodified_ordinance_ids:", result.considered_uncodified_ordinance_ids if result else [])
    print("blocking_uncodified_ordinance_ids:", result.blocking_uncodified_ordinance_ids if result else [])
    print("nonblocking_uncodified_ordinance_ids:", result.nonblocking_uncodified_ordinance_ids if result else [])
    for dependency in (result.dependency_results if result else []):
        print(
            f"ordinance {dependency.ordinance_number}: "
            f"affected_definitions={dependency.affected_definition_terms} "
            f"dependency_result={dependency.result.value}"
        )
    print(
        "verified assertion/unresolved reason:",
        result.diagnostic if result else "address fixture not available for deterministic offline audit",
    )


if __name__ == "__main__":
    main()
