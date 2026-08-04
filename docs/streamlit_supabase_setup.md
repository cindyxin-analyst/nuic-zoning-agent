# Streamlit Community Cloud + Supabase setup

This is a manual deployment runbook. The repository contains no real credentials and the application never calls Supabase from browser code.

## 1. Create Supabase persistence

1. Create a Supabase Free project.
2. Open SQL Editor and run `supabase/schema.sql`.
3. Confirm the `nuic-agent-data` bucket exists and is private.
4. In Project Settings, copy the Project URL and a server-side secret/service-role key. Do not use an anonymous key for server writes and do not expose the secret to Brenly's browser.
5. Keep RLS enabled with no anonymous read/write policy.

The current official Free Plan documentation lists a maximum configurable file size of 50 MB, 1 GB Storage quota, and 500 MB database-size quota. Limits can change; verify the project Usage and Storage Settings pages before deployment. NUIC independently rejects files above 50 MB and warns at a conservative 800 MB observed runtime usage. It has no upgrade or payment automation.

Free projects with low activity may pause after approximately seven days. Supabase currently documents a restore window in Studio; use **Restore project** and then reboot the Streamlit app. Confirm current terms in the Supabase project-pausing documentation.

## 2. Migrate existing local sources

Dry-run first:

```powershell
python scripts/migrate_local_sources_to_supabase.py
```

Set the four server-side environment values locally, then apply:

```powershell
python scripts/migrate_local_sources_to_supabase.py --apply
```

Limit a run with repeatable `--source-id SOURCE_ID`. Migration uses SHA-256 deduplication, verifies remote objects/rows, and never removes or modifies local source data.

## 3. Configure Streamlit Community Cloud

Connect Streamlit Community Cloud to the private GitHub repository. Create an app with:

- Branch: the reviewed deployment branch.
- Main file: `streamlit_app.py`.
- Python: 3.12.

In Advanced settings → Secrets, enter values in root TOML form:

```toml
NUIC_STORAGE_MODE = "supabase"
SUPABASE_URL = "https://PROJECT_REF.supabase.co"
SUPABASE_SECRET_KEY = "REPLACE_IN_STREAMLIT_ONLY"
SUPABASE_BUCKET = "nuic-agent-data"
NUIC_MAX_UPLOAD_MB = 50
```

Add `OPENAI_API_KEY` and other existing server settings only if their features require them. Do not create or commit `.streamlit/secrets.toml`. Community Cloud supports private GitHub repositories and private viewer invitations; keep the app private and invite only Brenly's email in Sharing.

## 4. Persistence verification

1. Open Source Manager and note storage/source counts.
2. Upload a small unique PDF; verify it becomes queryable only after processing/tests/activation succeed.
3. Add a public HTTPS Website Source; verify SSRF rejection for localhost/private addresses.
4. Deactivate and restore a test source and confirm status changes.
5. Reboot the app from Streamlit settings. Confirm Source Library, Active state, Supporting Sources and query retrieval return.
6. Redeploy the same commit and repeat the checks.
7. In Supabase, confirm private objects under `sources/{source_id}/...` and a versioned `runtime/manifest.json`.
8. If safe to do so, clear only the Streamlit temporary cache by reboot/redeploy and confirm the verified bundle is downloaded again.
9. Simulate an unavailable Supabase project: existing verified cache may support degraded reads, but Source Manager writes must report failure/not saved and must not show false Active/Success.

## 5. Runtime behavior

Local development defaults to `NUIC_STORAGE_MODE=local` and retains existing repository paths. Supabase mode fails closed when URL/key/bucket are absent. On startup it downloads and SHA-256-validates the runtime bundle into `NUIC_CACHE_DIR` or the OS temporary `nuic-agent` directory. A publish uploads versioned artifacts before advancing the runtime manifest; an empty or failed build cannot replace the previous manifest/index.

Object layout:

```text
sources/{source_id}/original/{filename}
sources/{source_id}/website/snapshot.html
sources/{source_id}/website/content.txt
sources/{source_id}/extracted/document.json
sources/{source_id}/chunks/{chunk}.jsonl
sources/{source_id}/index/{version}.sqlite3
sources/{source_id}/metadata.json
runtime/files/...
runtime/manifest.json
```

No public or signed URL is required: downloads use the server-side authenticated Storage API.

## Official references

- Streamlit deployment: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy
- Streamlit secrets: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management
- Streamlit private sharing: https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app
- Supabase file limits: https://supabase.com/docs/guides/storage/uploads/file-limits
- Supabase billing quotas: https://supabase.com/docs/guides/platform/billing-on-supabase
- Supabase project pausing: https://supabase.com/docs/guides/platform/free-project-pausing
