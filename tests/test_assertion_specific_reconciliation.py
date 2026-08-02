from __future__ import annotations

from src.ordinance_reconciliation import reconcile_zone
from src.uncodified_ordinances import parse_municode_uncodified_inventory


def _inventory(description: str):
    return parse_municode_uncodified_inventory(
        {"NewOrds": [{
            "Id": 1,
            "DocumentTitle": "D",
            "Description": description,
            "AmendedSections": [{
                "SectionTitle": "§ 345-6. - Definitions.",
                "ChunkId": "CH345ZO_ARTIGEPR_S345-6DE",
            }],
        }]},
        retrieved_at="2026-07-21T00:00:00Z",
        codified_snapshot_id="snapshot",
        codified_through="Ord",
    )


def test_same_zone_different_assertions_can_have_different_results():
    inventory = _inventory(
        "AN ORDINANCE AMENDING § 345-6 DEFINITIONS AND amending definition of Restaurant Category One."
    )
    height = reconcile_zone(inventory, zone="R-1", assertion_type="maximum_building_height")
    restaurant = reconcile_zone(inventory, zone="R-1", assertion_type="restaurant_use_permission")
    assert height.reconciliation_complete is True
    assert height.valid_as_of == "2026-07-21T00:00:00Z"
    assert height.nonblocking_uncodified_ordinance_ids == ["1"]
    assert restaurant.reconciliation_complete is False
    assert restaurant.valid_as_of is None
    assert restaurant.blocking_uncodified_ordinance_ids == ["1"]


def test_real_ordinance_26_014_unknown_definition_fails_closed_for_height():
    inventory = _inventory(
        "AN ORDINANCE OF THE JERSEY CITY MUNICIPAL COUNCIL AMENDING THE JERSEY CITY LAND DEVELOPMENT ORDINANCE, CHAPTER 345 ARTICLE 1 SECTION 6 DEFINITIONS."
    )
    result = reconcile_zone(inventory, zone="R-3", assertion_type="maximum_building_height")
    assert result.reconciliation_complete is False
    assert result.valid_as_of is None
    assert result.blocking_uncodified_ordinance_ids == ["1"]
    assert result.dependency_results[0].result.value == "dependency_unknown"
