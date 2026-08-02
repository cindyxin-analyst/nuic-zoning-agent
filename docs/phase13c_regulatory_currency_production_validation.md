# Phase 13C — Regulatory Currency and Production Validation

## Completion status

`Phase 13C code-complete, legal-data-blocked`.

## Confirmed production facts

- The official Journal Square attachment is a consolidated redevelopment plan,
  not amendment-only text. Its cover identifies the original adoption and an
  amendment history through Ordinance 25-086; pages 2–124 contain the complete
  plan, zones and appendices.
- Jersey City LDO ingestion is tied to official Municode product 16093,
  Supplement 52, Chapter `CH345ZO`. The snapshot reports online update metadata
  and codification through Ordinance 25-054. It is classified as
  `current_official_snapshot`, not timeless `verified_current`.
- 158 Glenwood Ave is recorded from official ArcGIS address, parcel and zoning
  services as Block 13204, Lot 65, R-3, zoning feature FID 53.
- 14 W Hamilton Pl is recorded as Block 10009, Lot 12, base zone H and Hamilton
  Park Historic District, historic feature OBJECTID 1.
- Resolution 23-836 authorizes the Planning Board to prepare and transmit a
  Jackson Hill amendment. It does not adopt the amendment. The related proposal
  therefore remains non-controlling.

## Currency policy

The typed statuses are `verified_current`, `current_official_snapshot`,
`verified_as_of_date`, `historical`, `superseded`, `currency_unknown`, and
`conflicting_sources`. Verified statuses require an explicit basis and official
verification sources. Section currency can override the document default.

Phase 11 accepts a valid official snapshot/as-of record in place of a fabricated
single effective date, but preserves its status. Superseded evidence and unknown
or conflicting currency remain ineligible.

## Legal-data blockers

- The LDO snapshot includes a list of adopted-but-not-yet-codified ordinances;
  it cannot be represented as permanently current.
- Journal Square is verified only through the amendment history printed in the
  retrieved consolidated document; a precise legal effective date is not stated.
- Resolution 23-836 is not an adoption instrument. No verified affected sections,
  affected zones, effective date, or production supersession can be asserted for
  `jackson_hill_p2023_0090`.
- Consequently the system can produce traceable `current_official_snapshot` or
  `verified_as_of_date` results, but this pass does not claim fully verified,
  timeless R-1/R-3 current-rule assertions.

## Audit commands

```powershell
python -m scripts.audit_regulatory_currency
python -m scripts.audit_amendment jackson_hill_p2023_0090
python -m scripts.audit_production_address "158 Glenwood Ave, Jersey City, NJ"
```
