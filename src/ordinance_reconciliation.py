from __future__ import annotations

from src.definition_dependency import resolve_definition_dependency
from src.schemas.regulatory_currency import (
    CurrencyHorizon,
    RegulatoryCurrencyStatus,
    SectionCurrency,
)
from src.schemas.uncodified_ordinances import (
    DefinitionDependencyResult,
    ReconciliationResult,
    OrdinanceImpactStatus,
    UncodifiedInventorySummary,
    UncodifiedOrdinanceInventory,
    UnresolvedOrdinanceDiagnostic,
)


ZONE_SECTIONS = {
    "R-1": {"345-41"},
    "R-3": {"345-43"},
}
ZONE_GENERAL_DEPENDENCIES = {"345-6"}


def reconcile_zone(
    inventory: UncodifiedOrdinanceInventory,
    *,
    zone: str,
    assertion_type: str | None = None,
    question_category: str | None = None,
) -> ReconciliationResult:
    zone_key = zone.upper()
    relevant_sections = ZONE_SECTIONS.get(zone_key, set())
    if assertion_type is None:
        relevant_sections = relevant_sections | ZONE_GENERAL_DEPENDENCIES
    return reconcile_sections(
        inventory,
        zone=zone_key,
        section_ids=relevant_sections,
        assertion_type=assertion_type,
        question_category=question_category,
    )


def reconcile_sections(
    inventory: UncodifiedOrdinanceInventory,
    *,
    section_ids: set[str],
    zone: str | None = None,
    assertion_type: str | None = None,
    question_category: str | None = None,
) -> ReconciliationResult:
    relevant: list[str] = []
    irrelevant: list[str] = []
    unresolved: list[str] = []
    considered: list[str] = []
    blocking: list[str] = []
    nonblocking: list[str] = []
    dependency_results = []
    unresolved_diagnostics: list[UnresolvedOrdinanceDiagnostic] = []
    for ordinance in inventory.ordinances:
        impact = ordinance.impact
        impact_sections = set(impact.affected_sections)
        considered.append(ordinance.ordinance_id)
        if impact.impact_status is OrdinanceImpactStatus.NO_CHAPTER_345_IMPACT:
            irrelevant.append(ordinance.ordinance_id)
            continue
        if impact.impact_status is OrdinanceImpactStatus.REDEVELOPMENT_PLAN_ONLY:
            irrelevant.append(ordinance.ordinance_id)
            continue
        if impact.impact_status is OrdinanceImpactStatus.MAP_ONLY_IMPACT:
            if assertion_type is None:
                unresolved.append(ordinance.ordinance_id)
                blocking.append(ordinance.ordinance_id)
                unresolved_diagnostics.append(_diagnostic(ordinance, zone=zone))
            else:
                nonblocking.append(ordinance.ordinance_id)
            continue
        if impact.impact_status is OrdinanceImpactStatus.CHAPTER_345_GENERAL_IMPACT:
            unresolved.append(ordinance.ordinance_id)
            blocking.append(ordinance.ordinance_id)
            unresolved_diagnostics.append(_diagnostic(ordinance, zone=zone, assertion_type=assertion_type))
            continue
        if impact.impact_status in {
            OrdinanceImpactStatus.AMBIGUOUS_IMPACT,
            OrdinanceImpactStatus.TEXT_UNAVAILABLE,
        }:
            if assertion_type is None:
                unresolved.append(ordinance.ordinance_id)
                blocking.append(ordinance.ordinance_id)
                unresolved_diagnostics.append(_diagnostic(ordinance, zone=zone, assertion_type=assertion_type))
            else:
                nonblocking.append(ordinance.ordinance_id)
            continue
        if impact_sections & section_ids:
            relevant.append(ordinance.ordinance_id)
            unresolved.append(ordinance.ordinance_id)
            blocking.append(ordinance.ordinance_id)
            unresolved_diagnostics.append(_diagnostic(ordinance, zone=zone, assertion_type=assertion_type))
        elif assertion_type and impact_sections & ZONE_GENERAL_DEPENDENCIES:
            dependency = resolve_definition_dependency(ordinance, assertion_type=assertion_type)
            dependency_results.append(dependency)
            relevant.append(ordinance.ordinance_id)
            if dependency.result in {
                DefinitionDependencyResult.DIRECT_DEPENDENCY,
                DefinitionDependencyResult.INDIRECT_DEPENDENCY,
                DefinitionDependencyResult.DEPENDENCY_UNKNOWN,
            }:
                unresolved.append(ordinance.ordinance_id)
                blocking.append(ordinance.ordinance_id)
                unresolved_diagnostics.append(_diagnostic(
                    ordinance, zone=zone, assertion_type=assertion_type,
                    blocks_assertion_types=[assertion_type],
                ))
            else:
                nonblocking.append(ordinance.ordinance_id)
        else:
            irrelevant.append(ordinance.ordinance_id)

    complete = not set(blocking or unresolved)
    return ReconciliationResult(
        zone=zone,
        assertion_type=assertion_type,
        question_category=question_category,
        codified_through=inventory.codified_through,
        audit_as_of=inventory.inventory_retrieved_at,
        reconciliation_checked_at=inventory.inventory_retrieved_at,
        inventory_retrieved_at=inventory.inventory_retrieved_at,
        inventory_valid_as_of=(inventory.inventory_retrieved_at if complete else None),
        valid_as_of=(inventory.inventory_retrieved_at if complete else None),
        source_snapshot_id=inventory.source_snapshot_id,
        considered_uncodified_ordinance_ids=sorted(set(considered)),
        relevant_uncodified_ordinance_ids=sorted(set(relevant)),
        irrelevant_uncodified_ordinance_ids=sorted(set(irrelevant)),
        unresolved_uncodified_ordinance_ids=sorted(set(unresolved)),
        blocking_uncodified_ordinance_ids=sorted(set(blocking)),
        nonblocking_uncodified_ordinance_ids=sorted(set(nonblocking)),
        dependency_results=dependency_results,
        unresolved_diagnostics=unresolved_diagnostics,
        reconciliation_complete=complete,
        diagnostic=(
            None if complete
            else "one or more assertion-relevant uncodified ordinances remain unresolved"
        ),
    )


def summarize_inventory(inventory: UncodifiedOrdinanceInventory) -> UncodifiedInventorySummary:
    diagnostics = [_diagnostic(item) for item in inventory.ordinances if item.reconciliation_status.value == "unresolved"]
    chapter_345 = [
        item for item in inventory.ordinances
        if "345" in item.impact.affected_chapters or item.impact.affected_sections
    ]
    unresolved_chapter_345 = [
        item for item in chapter_345 if item.reconciliation_status.value == "unresolved"
    ]
    r1 = reconcile_zone(inventory, zone="R-1", assertion_type="maximum_building_height")
    r3 = reconcile_zone(inventory, zone="R-3", assertion_type="maximum_building_height")
    total_unresolved = len(diagnostics)
    return UncodifiedInventorySummary(
        total_uncodified_ordinances=len(inventory.ordinances),
        total_resolved_ordinances=len(inventory.ordinances) - total_unresolved,
        total_unresolved_ordinances=total_unresolved,
        chapter_345_candidates=len(chapter_345),
        resolved_chapter_345_ordinances=len(chapter_345) - len(unresolved_chapter_345),
        unresolved_chapter_345_ordinances=len(unresolved_chapter_345),
        r1_relevant_ordinances=len(r1.relevant_uncodified_ordinance_ids),
        r1_unresolved_ordinances=len(r1.blocking_uncodified_ordinance_ids),
        r3_relevant_ordinances=len(r3.relevant_uncodified_ordinance_ids),
        r3_unresolved_ordinances=len(r3.blocking_uncodified_ordinance_ids),
        unresolved_ordinances=total_unresolved,
        unresolved_diagnostics=diagnostics,
    )


def _diagnostic(
    ordinance,
    *,
    zone: str | None = None,
    assertion_type: str | None = None,
    blocks_assertion_types: list[str] | None = None,
) -> UnresolvedOrdinanceDiagnostic:
    reasons = ordinance.impact.unresolved_reasons or ["manual_legal_review_required"]
    affected_scope = []
    if ordinance.impact.affected_chapters:
        affected_scope.extend(f"chapter:{item}" for item in ordinance.impact.affected_chapters)
    affected_scope.extend(f"section:{item}" for item in ordinance.impact.affected_sections)
    if zone:
        affected_scope.append(f"zone:{zone}")
    return UnresolvedOrdinanceDiagnostic(
        ordinance_id=ordinance.ordinance_id,
        ordinance_number=ordinance.ordinance_number,
        unresolved_reasons=reasons,
        affected_scope=affected_scope,
        blocks_r1=bool(ordinance.impact.affects_r1 or zone == "R-1"),
        blocks_r3=bool(ordinance.impact.affects_r3 or zone == "R-3"),
        blocks_assertion_types=blocks_assertion_types or ([assertion_type] if assertion_type else []),
        diagnostic=ordinance.impact.diagnostic,
    )


def build_section_currency(
    *,
    section_id: str,
    source_locator: str,
    inventory: UncodifiedOrdinanceInventory,
    reconciliation: ReconciliationResult,
    base_snapshot_id: str,
) -> SectionCurrency:
    status = (
        RegulatoryCurrencyStatus.VERIFIED_CURRENT_AS_OF
        if reconciliation.reconciliation_complete
        else RegulatoryCurrencyStatus.UNRESOLVED
    )
    kwargs = {}
    if status is RegulatoryCurrencyStatus.VERIFIED_CURRENT_AS_OF:
        kwargs = {
            "verified_at": inventory.inventory_retrieved_at,
            "valid_as_of": inventory.inventory_retrieved_at,
            "currency_horizon": CurrencyHorizon.ENACTMENTS_RECONCILED_THROUGH,
            "source_snapshot_id": inventory.source_snapshot_id,
            "verification_basis": (
                "Official codified snapshot plus Municode NewOrds inventory "
                "reconciled for this section."
            ),
        }
    return SectionCurrency(
        section_id=section_id,
        currency_status=status,
        source_locator=source_locator,
        audit_as_of=reconciliation.audit_as_of,
        reconciliation_checked_at=reconciliation.reconciliation_checked_at,
        inventory_retrieved_at=reconciliation.inventory_retrieved_at,
        base_snapshot_id=base_snapshot_id,
        codified_through=inventory.codified_through,
        uncodified_inventory_snapshot_id=inventory.source_snapshot_id,
        relevant_uncodified_ordinance_ids=reconciliation.relevant_uncodified_ordinance_ids,
        unresolved_ordinance_ids=reconciliation.unresolved_uncodified_ordinance_ids,
        reconciliation_complete=reconciliation.reconciliation_complete,
        **kwargs,
    )
