# Phase 14 - Base Zoning Ordinance Pipeline

Status: Phase 14 substantially complete, official procedure-source blocked.

Phase 14 extends the existing `jersey_city_ldo` ingestion and retrieval stack.
It does not create a second base-ordinance document ID.

## District inventory

The base zoning inventory is stored in `data/base_zoning_districts.json`.
It was built from the official Jersey City Zoning Districts layer and the
already ingested Municode LDO sections.

Production-ready districts in this pass:

- R-1 - §345-41
- R-2 - §345-42
- R-3 - §345-43
- R-4 - §345-44
- NC-1 - §345-46
- HC - §345-47

The H base district is classified as `historic_base_zone`. Ordinary use, bulk,
parking, and accessory-structure topics are marked not applicable for H rather
than treated as missing residential/commercial district tables. Historic
requirements are scoped to the H district, historic overlay, and historic design
standard sections.

## Topic scope

Base zoning questions are scoped by district plus topic. The scope registry maps
topics such as uses, height, parking, accessory structures, variance, historic
requirements, and definitions to real ingested LDO section IDs.

Unknown topics use controlled same-document fallback. They may retrieve context
but should not produce verified numeric assertions unless later validation finds
controlling evidence.

Phase 14.1 adds a district-by-topic readiness matrix. Topic status is intentionally
more precise than a single ready/blocked flag:

- `ready` means scoped official section evidence is indexed.
- `requires_project_details` means the ordinance source may be relevant but the
  answer cannot be completed without verified project/property facts.
- `blocked_missing_section` means the controlling procedure source is not present
  in the current indexed Chapter 345 source set.
- `not_applicable` means the district classification makes the topic inapplicable
  for that district, such as ordinary bulk tables for the H historic base zone.

## What can I build here?

The question is decomposed into independent topic requests:

- principal permitted uses
- conditional uses
- building height
- maximum stories
- setbacks
- building coverage
- parking/loading
- accessory structures
- nonconforming use and structure diligence flags
- zoning permit procedure
- site plan review
- conditional-use approval
- variance/waiver notes
- historic/overlay requirements where applicable

Each topic keeps its own section scope, evidence bundle, answer status, and
currency/reconciliation diagnostics. One unresolved topic does not erase other
topic evidence.

Conditional-use district evidence is retained separately from conditional-use
approval. The former can be ready when the district section lists conditional
uses. The latter remains project-fact dependent because applicability requires
the proposed use and approval path.

Nonconforming use/structure/lot topics are not treated as complete property-level
determinations. The current indexed LDO material contains limited
nonconforming-adjacent text, including supplementary zoning and sign-specific
rules, but not enough to decide existing use, abandonment, damage, reconstruction,
permit history, or lot status.

Zoning-permit and complete site-plan-review procedure topics are explicitly
blocked as missing controlling sections in this indexed source set. Supporting
references are not promoted into complete procedure answers.

The completeness manifest is stored at
`data/phase14_ldo_completeness_manifest.json`.

## Currency

Phase 13D.1 semantics remain active. Unresolved topic reconciliation uses
`audit_as_of` with `valid_as_of = null`. `dependency_unknown` continues to fail
closed.

## Limitations

The current LDO extraction does not include every possible base ordinance topic
from the broader municipal code, especially full zoning-permit, site-plan-review,
and nonconforming procedure material. Those topics are represented only where
real ingested sections exist, and otherwise fail closed with readiness diagnostics.


Phase 14 baseline:
561 passed / 0 failed / 19 skipped

Production-ready districts:
R-1
R-2
R-3
R-4
NC-1
HC

Special-context district:
H — historic topics ready; ordinary district topics not applicable

Official-source blockers:
zoning permit
controlling site-plan procedure
complete nonconforming determination

blocked_missing_section 不得被显示成“没有要求”
requires_project_details 不得被显示成“允许”
variance 不得被描述成保证获批
unresolved topic 的 valid_as_of 必须为 null