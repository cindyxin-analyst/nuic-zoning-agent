from __future__ import annotations

import pytest

from src.retrieval_scope import RetrievalScopeError, load_scope_registry, resolve_retrieval_scope


def test_r1_and_r3_scopes_do_not_cross_district_sections():
    r1 = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name="R-1", question_category="maximum_height")
    r3 = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name="R-3", question_category="maximum_height")
    assert any("S345-41" in item for item in r1.allowed_section_ids)
    assert not any("S345-43" in item for item in r1.allowed_section_ids)
    assert any("S345-43" in item for item in r3.allowed_section_ids)
    assert not any("S345-41" in item for item in r3.allowed_section_ids)


def test_parking_definitions_and_controlled_fallback_are_explicit():
    parking = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name="R-1", question_category="parking")
    definitions = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name="R-1", question_category="definitions")
    fallback = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name="R-1", question_category="unknown")
    assert any("S345-70" in item for item in parking.allowed_section_ids)
    assert any("S345-6DE" in item for item in definitions.allowed_section_ids)
    assert fallback.scope_fallback_used and fallback.allowed_section_ids


def test_invalid_scope_reference_fails_validation(tmp_path):
    path = tmp_path / "scope.json"
    path.write_text('{"documents":{"d":{"known_section_ids":[],"context_bindings":{"x":{"question_scopes":{"height":["fake"]}}}}}}', encoding="utf-8")
    with pytest.raises(RetrievalScopeError):
        load_scope_registry(path)


def test_journal_square_alias_resolves_zone3_scope():
    scope = resolve_retrieval_scope(document_id="journal_square_2060_rdp", context_name="Commercial Center", question_category="maximum_height")
    assert not scope.scope_fallback_used
    assert any("512d91fa" in item for item in scope.allowed_section_ids)
