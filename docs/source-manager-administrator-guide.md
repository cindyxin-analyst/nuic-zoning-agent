# Source Manager Administrator Guide

## Architecture

`data/zoning_registry.json` remains the canonical document registry. Managed fields are added to existing `documents` records. The same file contains the append-only Source Manager audit events, test-index metadata, active production-index pointer, and previous pointer. No `uploaded_sources.json` exists.

The service boundary is `src/source_manager/service.py`; atomic persistence and timestamped backups are in `src/source_manager/repository.py`. Existing PDF parsing, OCR configuration, HTML extraction, Document Resolver, zoning index, and Golden Gate remain authoritative.

Uploaded versions are immutable files under `storage/source_documents/managed/<document_id>/<hash>/`. Test indexes are metadata-isolated and cannot replace production. Activation writes a complete candidate registry through fsync and atomic replace. Backups are stored beside the registry under `data/backups/`.

## Permissions and authentication limitation

The project currently has no identity provider or user-account system. Production Source Manager requires an authentication provider before external deployment. The server-side guard defaults to denied.

- `NUIC_ENVIRONMENT=development`
- `NUIC_AUTH_MODE=local_bootstrap`
- `NUIC_LOCAL_SOURCE_MANAGER_ENABLED=true`
- `NUIC_LOCAL_SOURCE_MANAGER_USER_ID=local-cindy`
- `NUIC_LOCAL_SOURCE_MANAGER_NAME=Cindy`
- `NUIC_LOCAL_SOURCE_MANAGER_ROLE=source_manager`

Local bootstrap is accepted only in development or test and cannot be selected in the browser. Production should use `authenticated_allowlist` or `external_auth` with a trusted provider identity and the server-side `NUIC_SOURCE_MANAGER_ALLOWED_EMAILS` / `NUIC_SYSTEM_ADMIN_ALLOWED_EMAILS` lists. Missing identity or invalid configuration resolves to Viewer/Anonymous.

Configure `NUIC_SOURCE_MANAGER_ADMIN_NAME`, `NUIC_SOURCE_MANAGER_ADMIN_EMAIL`, and optionally `NUIC_SOURCE_MANAGER_ADMIN_MESSAGE` so denied users have an actionable contact. A production deployment should treat a missing administrator email as a configuration error.

Do not expose these as UI controls. Before production deployment, integrate the permission service with the organization’s authenticated identity/session provider and supply stable user IDs to audit events. Source Manager never exposes `.env`, API keys, database credentials, SSH, or permanent deletion.

## Dependencies and deployment

Install `requirements.txt`, configure OCR through the existing `NUIC_OCR_*` settings when scanned documents are supported, provide writable managed storage, and protect the registry and backups. Never share the active-index pointer between deployments without coordinated storage locking.

## Logs, backup, and restore

Business events are in the canonical registry audit log. Technical exceptions remain in server logs and public UI receives only an error reference. Back up the registry, managed source storage, extraction artifacts, index versions, and Golden Cases together. Restore a coherent set; do not copy only the registry.

## Verification commands

```powershell
python -m pytest tests/test_phase31_source_manager.py -q
python -m pytest tests/test_document_resolver.py tests/test_source_ingestion_framework.py tests/test_golden_production_gate.py -q
python -m scripts.verify_knowledge_runtime
python -m pytest -q
$env:RUN_LIVE_NETWORK_TESTS="1"
python -m pytest -q
streamlit run streamlit_app.py
```
# OpenAI runtime credentials

Configure `OPENAI_API_KEY` in the deployment platform's secret store. Optional
non-secret selectors are `OPENAI_PROJECT_ID`, `OPENAI_ORGANIZATION_ID`,
`OPENAI_PRIMARY_MODEL`, and `OPENAI_FALLBACK_MODEL`. Runtime controls are
`OPENAI_ENABLED`, `OPENAI_TIMEOUT_SECONDS`, `OPENAI_MAX_RETRIES`, and
`OPENAI_REQUIRED_FOR_SOURCE_PROCESSING`. Do not place a real key in a tracked
environment file or Docker build context.

Run `python -m scripts.verify_openai_runtime` for a local, non-networked check.
A live request requires both `RUN_LIVE_OPENAI_TESTS=1` and the explicit
`--live` flag. Output contains only an eight-character SHA-256 fingerprint.
Legacy `OPENAI_KEY`, `OPENAI_API_TOKEN`, and `OPENAI_SECRET_KEY` variables are
not loaded and must be migrated manually to `OPENAI_API_KEY`.

# Draft persistence boundary

Creating a Draft validates and stages the file (or validates and fingerprints
a URL), records optional metadata and missing fields, and commits the registry
record. It does not parse, OCR, call OpenAI, build FTS/vector data, or update the
production index. Processing and activation are separate operations. A failed
processing attempt preserves the staged source and Draft record for retry or
manual metadata completion.

Administrators can resolve new operation references with
`python -m scripts.inspect_source_operation_error <reference>`. This command
reads the internal operation log and must not be exposed to ordinary users.

# Public upload and automated activation

Public upload is controlled by the `SOURCE_MANAGER_*` settings documented in
`.env.sample`. It does not require a login, administrator token, allowlist, or
approval request. Each anonymous browser receives an unpredictable session ID;
the public workflow can only modify records created by that session. Rate,
pending-source, size, type, MIME/signature, archive, path, duplicate, and SSRF
controls remain mandatory.

The source file and Draft registry record are committed before automatic
processing starts. Parsing and test-index failures preserve the staged file and
record. A candidate is activated only after the test index can be built and an
FTS retrieval smoke test returns a chunk from the same document with lineage.
Incomplete or unverified metadata produces `provisional_supplemental` mode.
Such a source is searchable explicitly and may appear as an unverified
Supporting Source, but is never attached to zoning, overlay, or redevelopment
plan bindings and cannot override an official regulation. Only a source with
complete authority, jurisdiction, applicability, and currency metadata can use
`full_regulatory` mode.
