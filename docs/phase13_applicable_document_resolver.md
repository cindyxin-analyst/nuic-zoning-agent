# Phase 13: Unified Applicable Document Resolver

## Resolution contract

`resolve_applicable_documents(property_record=..., zoning_record=...)` deterministically maps structured zoning context through `data/zoning_registry.json`. It does not inspect address text, call a network service, or use an LLM.

The typed `ApplicableDocumentResolution` contains the address, base/RDP/overlay/historic context, ordered applicable documents, unresolved additional contexts, and documents that cannot currently participate in text retrieval. Every public document includes `document_id`, controlled `document_type`, title, applicability reason, and sequential priority.

## Precedence

1. A matched redevelopment plan is primary. An unknown asserted plan fails closed.
2. Without an RDP, a base zone resolves to the Jersey City LDO. R-1 and R-3 have explicit bindings; the general base-zone binding avoids address-specific registry entries.
3. Registered amendments and supplemental general provisions follow the primary RDP.
4. Registered overlay and historic regulations are additional documents. Unknown additional contexts are retained as diagnostics without removing an already resolved primary document.
5. The official zoning map is last because it identifies zoning geography and is not substantive regulatory text.
6. Duplicate IDs are merged deterministically, applicability reasons are combined, and final priorities are reassigned from 1.

Actual production IDs are:

- `jersey_city_ldo`
- `jersey_city_zoning_map`
- `jackson_hill_rdp`
- `jackson_hill_p2023_0090`
- `journal_square_2060_rdp`

## Agent and retrieval integration

`GetRegulatoryDocumentsToolInput` carries both the property and zoning record. The tool calls the unified resolver and retains its typed result while continuing to expose the backward-compatible `documents` list.

The evidence-package adapter passes all applicable IDs and the explicit unavailable list downstream. Only documents with a real local text representation enter search. Existing SQLite retrieval uses `allowed_document_ids`, so unrelated chunks cannot enter results. Retrieved chunks preserve `document_id`, source role, page/section metadata, and document priority.

If the primary document has no text ingestion, the orchestrator retains the applicable-document result but stops before extraction with a diagnostic `text_retrieval_unavailable:<document_id>`.

## Deterministic audited samples

These results use the existing audited local zoning contexts, not live service responses:

| Address | Ordered documents | Text-retrievable |
| --- | --- | --- |
| 285 Liberty Ave | `jersey_city_ldo`, `jersey_city_zoning_map` | none |
| 127-129 Warner Ave | `jackson_hill_rdp`, `jackson_hill_p2023_0090`, `jersey_city_ldo`, `jersey_city_zoning_map` | `jackson_hill_rdp` |
| 2859 Kennedy Blvd | `journal_square_2060_rdp`, `jersey_city_ldo`, `jersey_city_zoning_map` | none |

## Source limitations

- The LDO is registered to the existing official Municode source, but HTML ingestion and local chunks are still pending.
- The Journal Square plan has registry metadata but its local PDF/chunks are pending.
- The official zoning map is a real City ArcGIS interactive source and intentionally unavailable for regulatory text Q&A.
- No production historic-district regulation has a verified registry source yet. Historic contexts are reported as unresolved rather than mapped to an invented document.
- The Restaurant Overlay is registered to the existing LDO because its provisions reside in that document; deduplication retains one LDO record with both applicability reasons.
