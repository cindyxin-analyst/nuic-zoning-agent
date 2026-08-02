from __future__ import annotations

import json
from pathlib import Path

from src.document_resolver import load_registry, resolve_applicable_documents
from src.schemas.property import PropertyRecord, ZoningRecord


ROOT = Path(__file__).resolve().parents[1]


def test_at_least_three_historic_bindings_have_official_identity_and_fixture():
    registry = load_registry()
    bindings = registry["bindings"]["historic_districts"]
    fixtures = json.loads(
        (ROOT / "data/production_audit_fixtures/phase13d_addresses.json").read_text(encoding="utf-8")
    )["historic_cases"]
    fixture_values = {item["historic_source_value"] for item in fixtures.values()}
    assert len(bindings) >= 3
    for binding in bindings.values():
        assert binding["official_layer_url"].endswith("/Historic_Districts/FeatureServer/1")
        assert binding["official_field"] == "Name"
        assert binding["official_feature_id"]
        assert binding["official_gis_value"] in fixture_values


def test_historic_aliases_resolve_to_controlling_ldo_sections():
    result = resolve_applicable_documents(
        property_record=PropertyRecord(
            normalized_address="270 2nd St, Jersey City, New Jersey, 07302",
            source_name="Phase 13D fixture",
        ),
        zoning_record=ZoningRecord(base_zone="H", historic_district="Harsimus Cove"),
    )
    assert result.historic_district == "Harsimus Cove"
    assert "historic_district:Harsimus Cove" not in result.unresolved_contexts
    doc = next(item for item in result.applicable_documents if item.document_id == "jersey_city_ldo")
    assert doc.document_id == "jersey_city_ldo"
