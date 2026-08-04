# Streamlit Community Cloud deployment preparation

This document is preparation only. No deployment or Supabase migration was performed.

## Application and local commands

- Streamlit entry point: `streamlit_app.py`
- Python audited locally: 3.12.7
- Local install: `python -m pip install -r requirements.txt`
- Local run: `python -m streamlit run streamlit_app.py`
- GitHub preflight: `python scripts/preflight_github.py`
- Full offline suite: `python -m pytest -q`
- Live-network tests are marked `live_network` and should only be run deliberately with suitable credentials/network access.

`requirements.txt` contains the reproducible Python dependency set used by the application and tests. No `packages.txt` is required at present because the current dependencies provide Python wheels and no project-owned system executable is invoked.

## Community Cloud configuration

Select `streamlit_app.py` as the main file and a supported Python 3.12 runtime. Install from the root `requirements.txt`. Configure secrets through the Streamlit Cloud secret editor; never upload `.env` or `.streamlit/secrets.toml`.

Required only when the corresponding feature is enabled:

- `OPENAI_API_KEY` for model-backed processing; `OPENAI_PRIMARY_MODEL`, `OPENAI_FALLBACK_MODEL`, `OPENAI_PROJECT_ID`, and `OPENAI_ORGANIZATION_ID` are optional controls.
- `ADMIN_API_TOKEN` if the admin API is enabled.
- `HUD_API_TOKEN`, `CENSUS_API_KEY`, and `LICENSED_MARKET_API_KEY` for their respective optional data providers.
- `DOCUMENT_STORAGE_PROVIDER`, bucket/prefix settings, and provider credentials only after a remote-storage adapter is implemented.

All non-secret settings and safe defaults are documented in `.env.example`. Supabase variables are intentionally absent because this codebase does not yet implement a Supabase adapter.

## Data boundary

May be committed:

- source, skills, scripts, configuration, tests and fixtures;
- zoning registries, schemas, plan maps and small seed/reference data;
- canonical official regulatory PDFs and the currently required checked-in knowledge artifacts.

Must not be committed:

- `.env`, Streamlit secrets, credentials, keys or tokens;
- Source Manager uploads and managed copies;
- browser profiles, logs, caches, test workspaces, registry backups and temporary indexes;
- local databases and generated reports/build output.

## Current local-filesystem dependencies

- `src/settings.py` defines project-relative Source Manager staging, artifact, test-index, production-index, external cache, knowledge-artifact and knowledge-index paths.
- `src/source_manager/service.py` writes uploaded bytes, manifests, extracted content, chunks, test indexes and production-index candidates.
- `src/source_manager/repository.py` atomically updates the local registry and creates local backups.
- `src/source_manager/errors.py` appends operation errors under `storage/source_manager/`.
- `src/external_sources/registry.py` references canonical local official guidance under `storage/source_documents/`.
- `streamlit_app.py` and `src/ui/pages/` invoke Source Manager services that expect those local paths to be writable and persistent.

Community Cloud has an ephemeral local filesystem. Read-only canonical assets can ship with Git, but Source Manager uploads, activation state, registry updates and generated artifacts will not be durable across restarts without remote persistence.

## Next-stage Supabase migration map

Do not begin this work in the current cleanup. A later phase should add an adapter behind the existing storage configuration and migrate:

1. Uploaded/managed document bytes from the write paths in `src/source_manager/service.py` to Supabase Storage.
2. Source records, lifecycle state, audit events and repository backups from `src/source_manager/repository.py` to transactional tables.
3. Extraction artifacts, chunks and Source Manager test/production indexes written by `src/source_manager/service.py` to object storage plus metadata tables.
4. Operation error events from `src/source_manager/errors.py` to a structured log/audit table.
5. Website snapshots and external-source cache behind the settings in `src/settings.py` to durable object storage with expiry metadata.
6. UI/service download and preview calls in `streamlit_app.py` and `src/ui/pages/` to signed/object URLs through the adapter.

Keep the current local provider as the default for local development and tests. The migration must preserve registry schemas, validation behavior, citation applicability and all existing fixture paths.
