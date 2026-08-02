from __future__ import annotations

from src.retrieval_scope import resolve_retrieval_scope
from src.zoning_retrieval import search_chunks


def _search(document_id: str, zone: str, category: str, query: str):
    scope = resolve_retrieval_scope(document_id=document_id, context_name=zone, question_category=category)
    return scope, search_chunks(query, allowed_document_ids=[document_id], zone_name=zone, allowed_section_ids=scope.allowed_section_ids)


def test_r1_and_r3_return_real_scoped_ldo_evidence():
    for zone, marker in (("R-1", "345-41"), ("R-3", "345-43")):
        scope, evidence = _search("jersey_city_ldo", zone, "maximum_height", "maximum building height feet stories")
        assert evidence and not scope.scope_fallback_used
        assert all(item["document_id"] == "jersey_city_ldo" for item in evidence)
        assert any(marker in item["section"] for item in evidence)
        assert all(item.get("source_locator") and item.get("chunk_id") for item in evidence)


def test_journal_square_zone3_excludes_other_zone_bulk_evidence():
    _, evidence = _search("journal_square_2060_rdp", "Zone 3 - Commercial Center", "maximum_height", "maximum building height feet stories")
    assert evidence
    scoped = [item for item in evidence if item.get("zone_scope")]
    assert scoped and all("ZONE 3" in item["zone_scope"].upper() for item in scoped)


def test_official_map_never_enters_text_retrieval():
    assert search_chunks("zoning rules", allowed_document_ids=["jersey_city_zoning_map"]) == []
