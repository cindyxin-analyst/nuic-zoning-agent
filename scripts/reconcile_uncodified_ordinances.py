from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.ordinance_reconciliation import reconcile_sections, reconcile_zone
from src.schemas.uncodified_ordinances import UncodifiedOrdinanceInventory


DEFAULT_INVENTORY_PATH = Path("storage/extracted/jersey_city_uncodified_ordinances.json")
OUTPUT_PATH = Path("data/production_audit_fixtures/uncodified_reconciliation.json")


def _load_inventory(path: Path) -> UncodifiedOrdinanceInventory:
    return UncodifiedOrdinanceInventory.model_validate_json(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--zone", choices=["R-1", "R-3"])
    parser.add_argument("--section")
    parser.add_argument("--assertion-type")
    parser.add_argument("--question-category")
    parser.add_argument("--inventory", default=str(DEFAULT_INVENTORY_PATH))
    args = parser.parse_args()
    inventory = _load_inventory(Path(args.inventory))
    if args.zone:
        result = reconcile_zone(
            inventory,
            zone=args.zone,
            assertion_type=args.assertion_type,
            question_category=args.question_category,
        )
    elif args.section:
        section = args.section.replace("§", "").strip()
        result = reconcile_sections(inventory, section_ids={section}, zone=None)
    else:
        results = {
            "R-1": reconcile_zone(inventory, zone="R-1").model_dump(mode="json"),
            "R-3": reconcile_zone(inventory, zone="R-3").model_dump(mode="json"),
        }
        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_PATH.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
        for zone, value in results.items():
            print(zone, json.dumps(value, sort_keys=True))
        print("artifact:", OUTPUT_PATH)
        return
    print(json.dumps(result.model_dump(mode="json"), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
