# Phase 13B — Base Ordinance and Multi-Document Ingestion

## Status

Phase 13B is code-complete with production ingestion for the Jersey City LDO and
Journal Square 2060 plan. Amendment override remains data-blocked because the
registered Jackson Hill amendment relationship and legal effect are not verified.

## Production sources

| Document | Source | Format | Extracted | Chunks | Indexed |
| --- | --- | --- | ---: | ---: | ---: |
| `jersey_city_ldo` | Municode product 16093, Chapter 345 | structured HTML API | 64 sections | 135 | yes |
| `journal_square_2060_rdp` | Jersey City Open Data, Amd17 attachment | PDF | 124 pages | 159 | yes |
| `jackson_hill_rdp` | Jersey City Open Data official attachment | PDF | 33 pages | 61 | yes |

The zoning map remains non-textual. `jackson_hill_p2023_0090` remains
`pending_verification` and is not searched as controlling evidence.

## Retrieval scope

`data/retrieval_scope_registry.json` binds a document and canonical zoning
context to stable section IDs by question category. R-1 and R-3 use their own
district sections, with separately scoped parking, definitions, and general
provisions. Journal Square Zone 3 uses only Zone 3 use/bulk sections plus
explicit plan-wide sections. Unknown categories use a controlled same-document
fallback and emit diagnostics.

SQLite retrieval accepts both `allowed_document_ids` and
`allowed_section_ids`. Evidence records retain document priority, section ID,
section path, source locator, page metadata where applicable, and stable chunk
identity. Official map metadata never enters text retrieval.

## Amendment safety

An amendment is controlling only when its relationship is explicitly verified,
its parent document is known, and its zone/category applicability matches.
Effective-evidence preprocessing can mark original sections superseded and
removes them from current-rule evidence. Phase 11 rejects an evidence reference
marked `effective_for_current_rule=false` or carrying
`superseded_by_document_id`.

The Jackson Hill P2023-0090 entry has an official portal record, but its adoption
date, affected sections/zones, incorporation status, and separate legal effect
are not sufficiently established in the repository. It therefore produces an
unresolved relationship diagnostic and cannot override the consolidated plan.

## Commands

```powershell
python -m scripts.ingest_zoning_documents jersey_city_ldo
python -m scripts.ingest_zoning_documents journal_square_2060_rdp
python -m scripts.check_document_readiness
```

Ingestion is deterministic: Municode chunks use the section node ID plus a
normalized content hash; PDF section IDs derive from the zone/section path;
rebuilding the shared SQLite index is repeatable.

## Known limitations

- No verified production historic-district layer value exists in the audited
  fixtures, so no named historic binding was invented. Real LDO historic
  sections are ingested and ready for a future verified binding.
- Restaurant Overlay reuses the LDO and its real §345-59.5 section rather than
  creating a duplicate document.
- The LDO source has no PDF pages; citations use Municode node IDs, anchors, and
  section URLs. No page number is fabricated.
- Default tests use local official artifacts and deterministic fixtures. Live
  address/GIS tests remain gated by `RUN_LIVE_NETWORK_TESTS=1`.
