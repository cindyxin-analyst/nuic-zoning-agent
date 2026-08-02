from __future__ import annotations

import json
from pathlib import Path

from src.base_zoning_pipeline import canonicalize_base_zone, load_base_zoning_districts


ROOT = Path(__file__).resolve().parents[1]


def test_phase14_production_fixtures_cover_required_base_zones():
    fixtures = json.loads(
        (ROOT / "data/production_audit_fixtures/phase14_base_zoning_addresses.json").read_text(encoding="utf-8")
    )["cases"]
    zones = {item["base_zone"] for item in fixtures.values()}
    for zone in ["R-1", "R-2", "R-3", "R-4", "NC-1", "HC", "H"]:
        assert zone in zones
    for fixture in fixtures.values():
        assert fixture["zone_source_field"] == "ZONE"
        assert fixture["zone_source_value"] == fixture["base_zone"]
        assert fixture["section_id"]


def test_fixture_zones_match_registered_districts():
    districts = load_base_zoning_districts()
    fixtures = json.loads(
        (ROOT / "data/production_audit_fixtures/phase14_base_zoning_addresses.json").read_text(encoding="utf-8")
    )["cases"]
    for fixture in fixtures.values():
        code = canonicalize_base_zone(fixture["base_zone"], districts)
        assert fixture["section_id"] in districts[code].ordinance_section_ids
