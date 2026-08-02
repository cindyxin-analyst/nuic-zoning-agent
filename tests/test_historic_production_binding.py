from __future__ import annotations

import json
from pathlib import Path
from src.document_resolver import resolve_applicable_documents
from src.retrieval_scope import resolve_retrieval_scope
from src.schemas.property import PropertyRecord, ZoningRecord


def test_hamilton_park_official_binding_and_alias_deduplicate_ldo():
    fixture = json.loads((Path(__file__).resolve().parents[1] / "data/production_audit_fixtures/phase13c_addresses.json").read_text(encoding="utf-8"))["cases"]["historic"]
    result = resolve_applicable_documents(
        property_record=PropertyRecord(
            normalized_address=fixture["normalized_address"],
            source_name="Recorded official ArcGIS audit fixture",
        ),
        zoning_record=ZoningRecord(base_zone="H", historic_district="Hamilton Park"),
    )
    assert [item.document_id for item in result.applicable_documents].count("jersey_city_ldo") == 1
    assert result.historic_district == "Hamilton Park"
    scope = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name="Hamilton Park Historic District", question_category="design_standards")
    assert any("S345-71" in item for item in scope.allowed_section_ids)
