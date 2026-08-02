from __future__ import annotations

import json
import os
from pathlib import Path
import pytest

from src.agent.orchestrator import resolve_property_zoning
from src.document_resolver import load_registry, resolve_applicable_documents


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((ROOT / "data/production_audit_fixtures/phase13c_addresses.json").read_text(encoding="utf-8"))


def test_jackson_resolution_is_not_misclassified_as_adopting_instrument():
    amendment = load_registry()["documents"]["jackson_hill_p2023_0090"]
    assert amendment["legal_instrument_type"] == "resolution_authorizing_preparation"
    assert amendment["amendment_relationship_status"] == "unverified"
    assert amendment["effective_date"] is None
    assert amendment["affected_sections"] is None


def test_recorded_r1_r3_and_historic_cases_have_official_identity():
    assert FIXTURE["cases"]["r1"]["zone_feature_id"] == 242
    assert FIXTURE["cases"]["r3"]["zone_feature_id"] == 53
    assert FIXTURE["cases"]["historic"]["historic_feature_id"] == 1


@pytest.mark.live_network
@pytest.mark.skipif(os.getenv("RUN_LIVE_NETWORK_TESTS") != "1", reason="Set RUN_LIVE_NETWORK_TESTS=1")
@pytest.mark.parametrize("case_name", ["r3", "historic"])
def test_recorded_production_case_still_matches_live_official_layers(case_name):
    expected = FIXTURE["cases"][case_name]
    property_record, zoning = resolve_property_zoning(expected["input_address"])
    assert property_record.block == expected["block"]
    assert property_record.lot == expected["lot"]
    assert zoning.base_zone == expected["base_zone"]
    if case_name == "historic":
        assert zoning.historic_district == expected["historic_district"]
    resolution = resolve_applicable_documents(property_record=property_record, zoning_record=zoning)
    assert resolution.applicable_documents[0].document_id == "jersey_city_ldo"
