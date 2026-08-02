# Phase 13D - Uncodified Ordinance Reconciliation and Amendment Certification

Status: Phase 13D code-complete, legal-data-blocked.

The project now ingests the official Municode `NewOrds` inventory for Jersey
City product 16093 and stores a structured local artifact at
`storage/extracted/jersey_city_uncodified_ordinances.json`.

## Currency semantics

New current-law assertions must use temporal metadata instead of timeless
current language. `valid_as_of` is only present after current-law
reconciliation is complete. Incomplete reconciliation uses `audit_as_of` and
must leave `valid_as_of` null:

- `verified_at`
- `valid_as_of`
- `currency_horizon`
- `source_snapshot_id`
- `currency_status`
- `verification_basis`

The legacy `verified_current` enum value remains readable only for backward
compatibility. New promoted current-law output should use
`verified_current_as_of`.

## Uncodified inventory

The current official inventory discovered 73 Municode `NewOrds` records. The
artifact snapshot ID is:

`municode-16093-jersey_city_ldo-3063c1a88d798d3b-ceab8630cb164304`

The deterministic parser identified Chapter 345 or redevelopment-plan records
from official ordinance metadata and amended-section locators. No LLM or search
summary is used.

## Inventory and reconciliation statistics

Inventory unresolved counts and Chapter 345 unresolved counts are separate
metrics. The full Municode inventory can contain unresolved records that do not
block a specific R-1 or R-3 assertion.

The reconciliation output records:

- `total_uncodified_ordinances`
- `total_unresolved_ordinances`
- `chapter_345_candidates`
- `unresolved_chapter_345_ordinances`
- ordinance-level unresolved reasons

## R-1 and R-3 reconciliation

R-1 and R-3 are not promoted to `verified_current_as_of`.

The inventory does not directly amend §345-41 or §345-43, but Ordinance 26-014
amends §345-6 definitions. A general definitions section is not a universal
blocker. It blocks only assertion types whose definition dependencies match the
amended terms, or where the affected terms cannot be determined.

For the saved 26-014 official metadata, the full ordinance text/attachment is
not available through the Municode `NewOrds` payload. The affected definition
terms therefore remain unknown and dependency analysis fails closed for
assertion-specific current-law promotion.

Section currency therefore remains `unresolved` for:

- `CH345ZO_ARTVZODEST_S345-41NEHODI`
- `CH345ZO_ARTVZODEST_S345-43MUITMSEDI`

Assertion-specific reconciliation can still distinguish blockers:

- known unrelated definition amendment -> `no_dependency`, nonblocking
- known matched definition amendment -> `direct_dependency`, blocking
- unknown definition amendment -> `dependency_unknown`, blocking

## Jackson P2023-0090

The registered official evidence still supports only Resolution 23-836 as an
authorization to prepare an amendment. It is not treated as an adopting
instrument and does not enter current-rule evidence.

The certification artifact is `data/amendment_certifications.json`.

## Historic bindings

The registry now includes three official historic district bindings:

- Hamilton Park Historic District
- Harsimus Cove Historic District
- Van Vorst Park Historic District

Each binding references the official Historic Districts FeatureServer value and
has an address fixture verified by geocoding plus GIS intersection in
`data/production_audit_fixtures/phase13d_addresses.json`.

## Remaining legal blocks

Phase 13 cannot be marked complete yet because:

- the Chapter 345 uncodified inventory contains unresolved general/map impacts;
- R-1/R-3 section currency cannot yet be promoted to `verified_current_as_of`;
- Jackson P2023-0090 has no verified adopting instrument in registered
  evidence;
- no real production supersession has been certified into effective evidence.
