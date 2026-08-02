# Phase 22.1 External Source Governance Audit

## 1. Executive Summary

Phase 22.1 extends the existing external-source registry with governance,
lifecycle, static validation, an opt-in maintenance audit, authority/access UI
labels and real Streamlit AppTest coverage. It does not change or consume the
zoning evidence chain.

## 2. Files Changed

Added: `src/external_sources/validation.py`, `src/external_sources/audit.py`,
`scripts/audit_external_source_registry.py`, the governance documentation, and
five Phase 22.1 test modules.

Modified: existing external source models, registry, DTO service, UI renderer,
and their Phase 22 tests.

Deleted: none.

Intentionally unchanged: public endpoints/schemas, PropertyRecord,
ZoningRecord, Unified Property Q&A, What Can I Build, Supporting Sources,
Phase 11 validation, Phase 12 confidence and Phase 20 calculations.

## 3. Registry Metadata

Example:

```json
{
  "source_id": "jersey_city_tyler_portal",
  "source_type": "public_records_vendor",
  "authority_level": "official_research_source",
  "access_type": "mixed",
  "account_may_be_required": true,
  "automation_status": "link_only",
  "canonical_url": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice#/dashboard",
  "allowed_hostnames": ["jerseycitynj-energovpub.tylerhost.net"],
  "last_verified_on": "2026-07-28",
  "review_interval_days": 180,
  "review_owner": "NUIC data governance"
}
```

## 4. Registry Validation

Validation covers unique IDs/canonical URLs/display order, snake_case IDs,
HTTPS, hostname allowlists, credentials, CRLF, redirect parameters, link-only
parameter injection, login/account consistency, deprecation reasons, future
review dates, positive review intervals, external-only authority, and required
Hudson tax parameters.

Structured codes include `DUPLICATE_SOURCE_ID`,
`DUPLICATE_CANONICAL_URL`, `INVALID_SCHEME`, `HOSTNAME_NOT_ALLOWED`,
`CREDENTIAL_IN_URL`, `CRLF_DETECTED`, `UNSAFE_REDIRECT_PARAMETER`,
`INVALID_ACCESS_CONFIGURATION`, `MISSING_DEPRECATION_REASON`,
`INVALID_REVIEW_DATE`, `LINK_ONLY_PARAMETER_INJECTION`, and
`REQUIRED_FIXED_QUERY_MISSING`.

## 5. UI Integration

`Additional Property Research Tools` is a top-level peer after the property
analysis/raw matches, appears once, and contains one default-collapsed expander.
AppTest loads the real `streamlit_app.py`. Groups and source ordering are stable.
Buttons use container width and meaningful text; labels do not rely on color.

## 6. Source Classification

- Official government sources delivered through approved portals: Sheriff
  Sales, Tyler, Jersey City Code.
- Public records vendors: Official Records, Tax Records.
- Commercial platforms: Zillow, StreetEasy.
- Industry platform: Hudson County MLS.
- Official research authority labels: Sheriff, Official Records, Tyler, Code.
- Third-party research only: Tax Records, MLS, Zillow, StreetEasy.

## 7. Link Audit

The static audit was run and returned `static_valid=true`, zero issues, eight
enabled sources and no overdue reviews. It did not access the internet.

The external-site live audit was **not run**. It requires explicit
`RUN_EXTERNAL_LINK_AUDIT=1` plus `--live`.

## 8. Privacy and Security

No property parameters, credential storage, automated login, scraping, iframe,
session/cookie retention or evidence integration was added. Telemetry accepts
only event, source ID and category. Audit output omits complete query strings.

## 9. Tests

Phase 22.1 targeted: `37 passed`.

Full offline:

```text
python -m pytest -q --basetemp .pytest-phase22-1-full -p no:cacheprovider
1065 passed, 28 skipped in 22.44s
```

Existing official-service live suite:

```text
$env:RUN_LIVE_NETWORK_TESTS="1"
python -m pytest -q --basetemp .pytest-phase22-1-live -p no:cacheprovider
1091 passed, 2 skipped in 138.70s
```

## 10. Remaining Manual Tasks

Review URLs and access policies every 180 days; document portal migrations;
approve new sources and any parameterized-link policy; approve a construction
cost source before adding one; run optional reachability audits only as a
separate maintenance action.
