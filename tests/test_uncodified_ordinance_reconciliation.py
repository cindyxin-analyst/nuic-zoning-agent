from __future__ import annotations

from src.ordinance_reconciliation import reconcile_zone
from src.uncodified_ordinances import parse_municode_uncodified_inventory


def test_specific_r1_and_r3_impacts_are_identified_without_crossing_sections():
    payload = {"NewOrds": [
        {
            "Id": 41,
            "Title": "Ordinance No. A",
            "DocumentTitle": "A",
            "Description": "AN ORDINANCE AMENDING § 345-41.",
            "AmendedSections": [{"SectionTitle": "§ 345-41. - R-1.", "ChunkId": "CH345ZO_ARTVZODEST_S345-41NEHODI"}],
        },
        {
            "Id": 43,
            "Title": "Ordinance No. B",
            "DocumentTitle": "B",
            "Description": "AN ORDINANCE AMENDING § 345-43.",
            "AmendedSections": [{"SectionTitle": "§ 345-43. - R-3.", "ChunkId": "CH345ZO_ARTVZODEST_S345-43MUITMSEDI"}],
        },
    ]}
    inventory = parse_municode_uncodified_inventory(
        payload,
        retrieved_at="2026-07-21T00:00:00Z",
        codified_snapshot_id="snapshot",
        codified_through="Ord 1",
    )
    r1 = reconcile_zone(inventory, zone="R-1")
    r3 = reconcile_zone(inventory, zone="R-3")
    assert "41" in r1.relevant_uncodified_ordinance_ids
    assert "43" not in r1.relevant_uncodified_ordinance_ids
    assert "43" in r3.relevant_uncodified_ordinance_ids
    assert "41" not in r3.relevant_uncodified_ordinance_ids


def test_map_only_and_ambiguous_zoning_fail_closed():
    payload = {"NewOrds": [
        {
            "Id": 1,
            "Title": "Ordinance No. Map",
            "DocumentTitle": "Map",
            "Description": "AN ORDINANCE AMENDING CHAPTER 345 AND THE MUNICIPAL ZONING MAP.",
            "AmendedSections": [],
        },
        {
            "Id": 2,
            "Title": "Ordinance No. Z",
            "DocumentTitle": "Z",
            "Description": "AN ORDINANCE CONCERNING ZONING ADMINISTRATION.",
            "AmendedSections": [],
        },
    ]}
    inventory = parse_municode_uncodified_inventory(
        payload,
        retrieved_at="2026-07-21T00:00:00Z",
        codified_snapshot_id="snapshot",
        codified_through="Ord 1",
    )
    result = reconcile_zone(inventory, zone="R-1")
    assert result.reconciliation_complete is False
    assert result.unresolved_uncodified_ordinance_ids == ["1", "2"]
