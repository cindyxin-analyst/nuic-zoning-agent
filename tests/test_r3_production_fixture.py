from __future__ import annotations

import json
from pathlib import Path
from src.retrieval_scope import resolve_retrieval_scope
from src.zoning_retrieval import search_chunks


FIXTURE = json.loads((Path(__file__).resolve().parents[1] / "data/production_audit_fixtures/phase13c_addresses.json").read_text(encoding="utf-8"))


def test_r3_fixture_is_traceable_to_official_gis_feature():
    case = FIXTURE["cases"]["r3"]
    assert case["base_zone"] == case["zone_source_value"] == "R-3"
    assert case["zone_feature_id"] == 53
    assert FIXTURE["official_sources"]["zoning"].startswith("https://services2.arcgis.com/")


def test_r3_fixture_retrieval_uses_345_43_not_345_41():
    scope = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name="R-3", question_category="maximum_height")
    evidence = search_chunks("maximum building height stories", allowed_document_ids=["jersey_city_ldo"], zone_name="R-3", allowed_section_ids=scope.allowed_section_ids)
    district = [item for item in evidence if item.get("zone_match")]
    assert district and all("345-43" in item["section"] for item in district)
    assert not any("345-41" in item["section"] for item in evidence)
