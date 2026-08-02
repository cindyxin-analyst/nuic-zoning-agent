from __future__ import annotations

import json

from src.html_ingestion import ingest_municode_document


class Response:
    content = b'{"official":"fixture"}'
    def raise_for_status(self): return None
    def json(self):
        return {"Docs": [{
            "Id": "CH345ZO_ARTVZODEST_S345-41NEHODI",
            "DocOrderId": 1,
            "Title": "§ 345-41. - R-1 Neighborhood Housing District.",
            "Content": "<p>Maximum building height is three stories.</p>",
        }]}


class Session:
    @staticmethod
    def get(*args, **kwargs): return Response()


def test_municode_ingestion_is_section_aware_and_idempotent(tmp_path, monkeypatch):
    import src.html_ingestion as module
    monkeypatch.setattr(module, "EXTRACTED_DIR", tmp_path / "extracted")
    monkeypatch.setattr(module, "CHUNKS_DIR", tmp_path / "chunks")
    document = {
        "document_title": "Official LDO", "document_type": "land_development_ordinance",
        "document_url": "https://official.example/code", "structured_source_url": "https://official.example/api",
        "municode_product_id": 16093, "municode_root_node_id": "CH345ZO",
        "source_type": "official", "effective_date": None,
    }
    first = ingest_municode_document("jersey_city_ldo", document, session=Session)
    second = ingest_municode_document("jersey_city_ldo", document, session=Session)
    assert first[2] == second[2]
    chunk = first[2][0]
    assert chunk["document_id"] == "jersey_city_ldo"
    assert chunk["section_id"] == "CH345ZO_ARTVZODEST_S345-41NEHODI"
    assert chunk["source_locator"].startswith("municode:16093:")
    assert chunk["source_format"] == "municode_html"
    extracted = json.loads(first[0].read_text(encoding="utf-8"))
    assert extracted["content_hash"] and extracted["sections"][0]["section_path"]
