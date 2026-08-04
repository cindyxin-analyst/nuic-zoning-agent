# GitHub file audit

Audit date: 2026-08-03. The audit covers the full working tree, including ignored files and Git internals. Sizes are binary MiB.

## Repository state

- Branch: `main`
- Remote: `origin` points to the existing private-repository URL; it was not changed.
- Initial index: 4,153 tracked paths; 3,390 runtime/test paths were staged for index-only removal, leaving 763 tracked paths before later manual additions.
- Initial untracked set: 17,313 paths before the expanded ignore rules, mostly pytest workspaces and runtime Source Manager data.
- The working tree was already dirty before this audit. Existing application and test changes were preserved.
- Browser profiles, root pytest workspaces, `storage/test_tmp*`, `storage/cache`, and generated demo output were removed from the Git index with `git rm --cached`; local copies were not deleted.

## Directory classification

| Classification | Directories | Git policy |
| --- | --- | --- |
| Source code and entry points | `src/`, `scripts/`, `skills/`, `streamlit_app.py`, `app.py` | Commit |
| Static configuration | `config/`, root configuration files, `.env.example`, `.env.sample` | Commit, excluding secrets |
| Tests and durable fixtures | `tests/`, `baselines/`, `validation/`, `evidence/`, `data/production_audit_fixtures/`, `data/samples/`, `data/schemas/` | Commit |
| Necessary regulatory data | registry JSON files in `data/`, `data/plan_maps/`, `data/spatial_sources/`, canonical PDFs in `storage/raw_pdfs/` and `storage/source_documents/`, checked-in `storage/extracted/`, `storage/chunks/`, `storage/indexes/zoning_documents/`, and `storage/knowledge_artifacts/` | Commit while these remain required local deployment assets |
| Runtime-generated data | `storage/source_manager/`, `storage/source_documents/managed/`, `storage/cache/`, `storage/test_tmp*/`, `storage/uploads/`, `storage/runtime/`, `storage/tmp/`, `storage/logs/`, `storage/session/`, `storage/downloads/`, `storage/website_snapshots/`, `storage/rebuilds/` | Keep local; do not commit |
| Other generated data | `.pytest*/`, `.test-*/`, `.phase20-chrome-profile/`, `.phase21-rollback-test-temp/`, `data/backups/`, `data/demo_outputs/`, `dist/`, `build/`, logs and coverage output | Keep local; do not commit |

The canonical extraction/index directories are intentionally not blanket-ignored: the current application has `REQUIRE_KNOWLEDGE_INDEX_ON_STARTUP=true`, and the small checked-in artifacts are required until a later storage migration is implemented.

## Files over 25 MiB

| Path | Size | Necessary | Ordinary Git | Git LFS | Supabase | Runtime generated | Recommendation |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| `.phase20-chrome-profile/optimization_guide_model_store/43/63922A0C010C80A5/BD9F8C844835F132/model.tflite` | 35.07 MiB | No | No | No | No | Yes | Removed from index only; keep ignored or delete locally at the owner's discretion. |
| `.git/objects/fe/cc59648b98e64102ce3b2726d78a22f31d11a5` | 31.75 MiB | Git internal | Not a project path | No | No | Git object database | Do not manipulate directly. It may remain until normal Git maintenance/history decisions. |
| `.venv/Lib/site-packages/pymupdf/mupdfcpp64.dll` | 25.07 MiB | Local dependency only | No | No | No | Installed environment | Keep in ignored `.venv`; reproduce from `requirements.txt`. |

Threshold summary: 3 files exceed 25 MiB; 0 exceed 50 MiB; 0 exceed 90 MiB; 0 exceed 100 MiB. After index cleanup, no currently tracked project file exceeds 25 MiB. Git LFS is not needed now. If future official regulatory PDFs approach 100 MiB, evaluate LFS or object storage before adding them; do not put user uploads in LFS.

## Credentials and paths

- Local `.env`: one `OPENAI_API_KEY` value was detected at line 38. The value was not printed. The file remains local and ignored.
- No tracked `.env`, `secrets.toml`, PEM/key file, credentials JSON, private-key block, GitHub token, database connection string, or hard-coded password was found in the current source scan.
- No sensitive filename was found in the inspected Git history. No history rewrite was performed. If a later full history scanner finds an old credential, revoke/rotate that credential before any history cleanup.
- No hard-coded `E:\\Job\\NUIC`, Windows user-profile path, `/Users/...`, or `/home/...` path was found in executable source/configuration. Runtime paths use project-relative defaults or environment variables.

## Large regulatory assets

The existing canonical regulatory PDFs are well below the audited thresholds and remain ordinary Git candidates for this private repository. They were not deleted or moved. Future user-uploaded documents under the managed Source Manager paths must remain outside Git and are candidates for Supabase object storage in a later phase.

## Verification results

- `python scripts/preflight_github.py`: passed, 0 warnings.
- `python -m pytest -q`: 1,646 passed, 32 skipped, 138 setup errors caused by access-denied cleanup of legacy pytest temporary directories.
- Representative clean-temp rerun: `python -m pytest tests/test_source_manager_draft_upload.py -q --basetemp .pytest-preflight-diagnostic -p no:cacheprovider`: 10 passed.
- Full clean-temp offline rerun: `python -m pytest -q --basetemp .pytest-github-preflight-full -p no:cacheprovider`: 1,783 passed, 32 skipped, 1 pre-existing failure in `tests/test_phase31_source_manager.py::test_audit_log_is_append_only`. The test reads the default registry audit history and sees events from earlier local Source Manager runs.
