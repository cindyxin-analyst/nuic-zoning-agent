# External Source Registry

The Phase 22 registry provides link-only research entry points. It is separate
from Supporting Sources: the Agent does not read these sites, use them as
evidence, alter confidence, or feed their content into calculations.

| Source | Type | Access | Automation | Allowed hostname |
|---|---|---|---|---|
| Hudson County Sheriff Sales | official government | public | link only | salesweb.civilview.com |
| Hudson Official Records | public records vendor | public | link only | acclaim.hcnj.us |
| Jersey City Tyler Portal | official government | optional account | link only | jerseycitynj-energovpub.tylerhost.net |
| Hudson County Tax Records | public records vendor | public | link only | taxrecords-nj.com |
| Hudson County MLS | industry platform | login required | link only | hudson.paragonrels.com |
| Zillow | commercial platform | public | link only | www.zillow.com |
| StreetEasy | commercial platform | public | link only | streeteasy.com |
| Jersey City Code | official government | public | link only | library.municode.com |

All entries were recorded as verified on 2026-07-28 with a 180-day review
interval and `NUIC data governance` as review owner. Review expiry marks an
entry `review_required`; it does not make an availability or truth claim.

## Maintenance

Run the offline audit:

```powershell
python -m scripts.audit_external_source_registry
```

Write JSON:

```powershell
python -m scripts.audit_external_source_registry --output reports/external-source-registry-audit.json
```

Live reachability is optional and requires both `--live` and
`RUN_EXTERNAL_LINK_AUDIT=1`. It does not log in, submit forms, retain cookies,
pass property data, or scrape content.

URL changes must retain an audit note with the former URL, change date, reason,
and reviewer. Disable or deprecate an entry with a reason; it will remain in the
registry but disappear from the UI. New sources require human confirmation of
name, source type, authority, canonical URL/hostname, access policy, login
requirements, parameter policy, public-use policy, review owner and verification
date. Parameterized links remain forbidden until separately approved and tested.

No construction-cost source is registered because an approved website and
access policy have not been supplied. Automated login, scraping, credential
storage, CAPTCHA/paywall bypass and iframe embedding are prohibited.
