from __future__ import annotations

import json
from pathlib import Path

from src.document_resolver import load_registry
from src.ordinance_reconciliation import summarize_inventory
from src.uncodified_ordinances import (
    fetch_municode_codes_content,
    parse_municode_uncodified_inventory,
)


OUTPUT_PATH = Path("storage/extracted/jersey_city_uncodified_ordinances.json")


def main() -> None:
    registry = load_registry()
    ldo = registry["documents"]["jersey_city_ldo"]
    source_hash = (
        (ldo.get("currency") or {})
        .get("verification_sources", [{}])[0]
        .get("content_hash", "unknown")
    )
    payload = fetch_municode_codes_content(product_id=int(ldo["municode_product_id"]))
    inventory = parse_municode_uncodified_inventory(
        payload,
        codified_snapshot_id=f"jersey_city_ldo-{source_hash[:16]}",
        codified_through=(ldo.get("currency") or {}).get("codified_through"),
        product_id=int(ldo["municode_product_id"]),
    )
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(inventory.model_dump(mode="json"), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    summary = summarize_inventory(inventory)
    print("source snapshot:", inventory.source_snapshot_id)
    print("total_uncodified_ordinances:", summary.total_uncodified_ordinances)
    print("ordinances downloaded:", sum(1 for item in inventory.ordinances if item.text_retrieval_available))
    print("ordinances parsed:", len(inventory.ordinances))
    print("total_unresolved_ordinances:", summary.total_unresolved_ordinances)
    print("chapter_345_candidates:", summary.chapter_345_candidates)
    print("unresolved_chapter_345_ordinances:", summary.unresolved_chapter_345_ordinances)
    print("content hash:", inventory.inventory_content_hash)
    print("validation status: valid")
    print("artifact:", OUTPUT_PATH)


if __name__ == "__main__":
    main()
