from __future__ import annotations

import json
from pathlib import Path

from src.document_resolver import load_registry


FIXTURE_PATH = Path("data/production_audit_fixtures/phase13d_addresses.json")


def main() -> None:
    registry = load_registry()
    bindings = registry["bindings"].get("historic_districts", {})
    fixtures = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["historic_cases"]
    by_value = {
        value["historic_source_value"]: value
        for value in fixtures.values()
    }
    print("Historic district production bindings")
    for canonical, binding in sorted(bindings.items()):
        official_value = binding.get("official_gis_value")
        fixture = by_value.get(official_value)
        status = "ready" if fixture else "missing_fixture"
        print(
            f"{canonical} | feature={binding.get('official_feature_id')} | "
            f"document={binding.get('primary_document_id')} | "
            f"sections={','.join(binding.get('applicable_sections', []))} | "
            f"example={fixture.get('input_address') if fixture else None} | {status}"
        )


if __name__ == "__main__":
    main()
