from __future__ import annotations

from src.uncodified_ordinances import parse_municode_uncodified_inventory


def _payload():
    return {
        "NewOrds": [{
            "Id": 1,
            "Title": "Ordinance No. 26-014",
            "DocumentTitle": "26-014",
            "Description": "AN ORDINANCE AMENDING CHAPTER 345 ARTICLE 1 SECTION 6 DEFINITIONS.",
            "AdoptionDate": "2026-03-11T00:00:00",
            "EffectiveDate": None,
            "PdfText": None,
            "PDFBlobExists": False,
            "AmendedSections": [{
                "SectionTitle": "§ 345-6. - Definitions.",
                "ChunkId": "CH345ZO_ARTIGEPR_S345-6DE",
            }],
        }]
    }


def test_municode_inventory_parse_is_deterministic_and_preserves_unknowns():
    first = parse_municode_uncodified_inventory(
        _payload(),
        retrieved_at="2026-07-21T00:00:00Z",
        codified_snapshot_id="snapshot-a",
        codified_through="Ordinance 25-054",
    )
    second = parse_municode_uncodified_inventory(
        _payload(),
        retrieved_at="2026-07-22T00:00:00Z",
        codified_snapshot_id="snapshot-a",
        codified_through="Ordinance 25-054",
    )
    assert first.inventory_content_hash == second.inventory_content_hash
    assert first.source_snapshot_id == second.source_snapshot_id
    record = first.ordinances[0]
    assert record.effective_date is None
    assert record.text_retrieval_available is False
    assert record.impact.affects_r1 is True
    assert record.impact.affects_r3 is True


def test_empty_official_inventory_does_not_create_fake_reconciliation():
    inventory = parse_municode_uncodified_inventory(
        {"NewOrds": []},
        retrieved_at="2026-07-21T00:00:00Z",
        codified_snapshot_id="snapshot-a",
        codified_through=None,
    )
    assert inventory.ordinances == []
    assert inventory.inventory_content_hash
