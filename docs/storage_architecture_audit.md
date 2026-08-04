# Source Manager persistence architecture audit

## Entry points and local persistence

| Concern | Current entry/read-write location |
| --- | --- |
| PDF upload | `src/ui/pages/source_manager.py::_add_source` reads `UploadedFile` as bytes; `SourceManagerService.create_draft_source` validates and stages it. |
| Website URL | The same UI creates a URL draft; `fetch_public_source_url` applies SSRF/redirect/size/content checks and processing stages the bounded response. |
| Registry and status | `SourceManagerRepository` reads/writes `data/zoning_registry.json`; Draft through Failed/Active states and append-only audit events are embedded in it. |
| Extracted JSON and chunks | `SourceManagerService.process` writes `storage/source_manager/artifacts/{source_id}`. |
| Test index | `build_test_index` writes versioned SQLite under `storage/source_manager/test_indexes`. |
| Production index | `activate` builds a new version under `storage/source_manager/production_indexes`, validates it, then changes the registry manifest pointer. The previous index is retained. |
| Website snapshot/cache | A fetched Website Source is staged like an upload; external GIS/website cache defaults live under `storage/cache`. |
| Rebuild entry | `build_source_test_index`, `build_test_index`, and `activate` call `src.zoning_retrieval.rebuild_index`. |
| Query loading | `src/zoning_retrieval.py` loads the current SQLite index; document applicability loads the registry through `src/document_resolver.py`. |

## Compatibility boundary

`src/storage_backend.py` supplies `LocalStorageBackend` and `SupabaseStorageBackend`. Local mode leaves all existing paths and behavior intact. Supabase mode restores a SHA-256-verified runtime bundle into `tempfile.gettempdir()/nuic-agent` (or `NUIC_CACHE_DIR`) and gives the unchanged domain pipeline that project-shaped temporary root.

`SourceManagerRepository.save` is the commit boundary: source metadata and versioned artifacts are uploaded first, then the versioned runtime manifest is updated. A failure raises and cannot publish a false Active state remotely. On startup, an empty or hash-invalid bundle is rejected; a previously verified cache can serve reads in degraded mode, but subsequent cloud writes still fail closed.

## Data classification

Seed data remains in Git: base registry/bindings, official regulatory PDFs, canonical extracted/chunk artifacts, schemas, plan maps and test fixtures. Runtime user data moves to Supabase: uploaded/managed documents, Website snapshots, processing artifacts, source status/metadata/audit events, test indexes, versioned production indexes and the runtime manifest.

The project uses SQLite FTS, not FAISS or Chroma. No vector database directory is currently part of the query path.
