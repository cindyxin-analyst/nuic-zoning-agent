from __future__ import annotations

import json
from pathlib import Path

from src.spatial_source_registry import load_spatial_source_registry

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    records = load_spatial_source_registry()
    candidates = [
        item.model_dump(mode="json")
        for item in records
        if any(term in item.title.casefold() for term in ("curb", "right-of-way", "street", "parcel"))
    ]
    payload = {
        "status": "registry_audit_complete",
        "candidate_count": len(candidates),
        "candidates": candidates,
        "warning": "Name similarity is discovery evidence only and does not make a layer controlling.",
    }
    output = ROOT / "artifacts" / "phase16_1_spatial_source_discovery.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    output.with_suffix(".md").write_text(
        "# Phase 16.1 spatial source discovery\n\n"
        "Registry candidates were inventoried. No unavailable source was promoted to verified.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
