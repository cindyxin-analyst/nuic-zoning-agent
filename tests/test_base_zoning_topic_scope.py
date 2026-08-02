from __future__ import annotations

from src.retrieval_scope import resolve_retrieval_scope


def test_district_scopes_do_not_cross_controlling_sections():
    expectations = {
        "R-1": "S345-41",
        "R-2": "S345-42",
        "R-3": "S345-43",
        "R-4": "S345-44",
        "NC-1": "S345-46",
        "HC": "S345-47",
    }
    for zone, marker in expectations.items():
        scope = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name=zone, question_category="building_height")
        assert any(marker in section for section in scope.allowed_section_ids)
        for other in set(expectations.values()) - {marker}:
            assert not any(other in section for section in scope.allowed_section_ids)


def test_general_topic_scopes_include_real_general_sections():
    parking = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name="R-2", question_category="parking")
    definitions = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name="R-4", question_category="definitions")
    accessory = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name="NC-1", question_category="accessory_structures")
    procedure = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name="HC", question_category="variance")
    fallback = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name="R-1", question_category="unknown_topic")
    assert any("S345-70" in section for section in parking.allowed_section_ids)
    assert any("S345-6DE" in section for section in definitions.allowed_section_ids)
    assert any("S345-60" in section for section in accessory.allowed_section_ids)
    assert any("S345-39" in section for section in procedure.allowed_section_ids)
    assert fallback.scope_fallback_used
