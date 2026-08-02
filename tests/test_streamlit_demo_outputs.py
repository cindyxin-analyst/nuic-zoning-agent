from __future__ import annotations

import json
from pathlib import Path


DEMO_DIR = Path(__file__).resolve().parents[1] / "data" / "demo_outputs"
EXPECTED_FILES = {
    "127_129_warner.json",
    "285_liberty.json",
    "2859_kennedy.json",
}
REQUIRED_KEYS = {
    "property",
    "zoning",
    "development_potential",
    "opportunities",
    "constraints",
    "source_evidence",
}


def test_demo_outputs_are_valid_and_schema_consistent() -> None:
    assert {path.name for path in DEMO_DIR.glob("*.json")} >= EXPECTED_FILES
    for filename in EXPECTED_FILES:
        with (DEMO_DIR / filename).open("r", encoding="utf-8") as file:
            payload = json.load(file)
        assert REQUIRED_KEYS <= payload.keys()
        assert isinstance(payload["opportunities"], list)
        assert isinstance(payload["constraints"], list)
        assert set(payload["source_evidence"]) == {"gis", "documents"}
        assert payload["property"]["address"]
