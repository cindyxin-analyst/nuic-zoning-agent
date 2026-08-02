from __future__ import annotations

from src.definition_dependency import resolve_definition_dependency
from src.schemas.uncodified_ordinances import DefinitionDependencyResult
from src.uncodified_ordinances import parse_municode_uncodified_inventory


def _inventory_for_definition(description: str):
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


def test_restaurant_definition_does_not_block_height_dependency():
    ordinance = _inventory_for_definition(
        "AN ORDINANCE AMENDING § 345-6 DEFINITIONS AND amending definition of Restaurant Category One."
    ).ordinances[0]
    dependency = resolve_definition_dependency(ordinance, assertion_type="maximum_building_height")
    assert dependency.result is DefinitionDependencyResult.NO_DEPENDENCY
    assert dependency.affected_definition_terms == ["restaurant_category_one"]


def test_restaurant_definition_blocks_restaurant_use_dependency():
    ordinance = _inventory_for_definition(
        "AN ORDINANCE AMENDING § 345-6 DEFINITIONS AND amending definition of Category One Restaurant."
    ).ordinances[0]
    dependency = resolve_definition_dependency(ordinance, assertion_type="restaurant_use_permission")
    assert dependency.result is DefinitionDependencyResult.DIRECT_DEPENDENCY


def test_unknown_definition_and_unknown_assertion_fail_closed():
    ordinance = _inventory_for_definition(
        "AN ORDINANCE AMENDING CHAPTER 345 ARTICLE 1 SECTION 6 DEFINITIONS."
    ).ordinances[0]
    assert resolve_definition_dependency(
        ordinance, assertion_type="maximum_building_height"
    ).result is DefinitionDependencyResult.DEPENDENCY_UNKNOWN
    assert resolve_definition_dependency(
        ordinance, assertion_type="not_registered"
    ).result is DefinitionDependencyResult.DEPENDENCY_UNKNOWN
