# Case A — Source Cross-check

## Case Information

**Case ID:** CASE-A  
**Address:** 285 Liberty Avenue, Jersey City, NJ  
**Case Type:** Base Zoning Validation  
**Phase 2 Status:** Partial cross-source validation complete

---

# 1. Parcel Identity Cross-check

| Field | Interactive Zoning Map | Parcel API | Other Official Parcel Source | Match |
|---|---|---|---|---|
| Address | 285 Liberty Avenue | 285 LIBERTY AVENUE | NOT CHECKED | MATCH between checked sources |
| Block | 3304 | 3304 | NOT CHECKED | MATCH between checked sources |
| Lot | 46 | 46 | NOT CHECKED | MATCH between checked sources |
| Qualifier | None observed | null | NOT CHECKED | MATCH between checked sources |
| Parcel Location | Confirmed manually | Representative point at -74.0591751708, 40.7471603761 | NOT CHECKED | PARTIAL — third source pending |
| Parcel Geometry | Not verified in Phase 1 | Polygon | NOT CHECKED | PARTIAL — geometry cross-check pending |
| Lot Area / Area Measure | 3,949 SF calculated from 39.49 × 100 ft | shape_area = 4,072.92291354 | NOT CHECKED | PARTIAL_MATCH / measurement discrepancy |

---

## Parcel Identity Result

### Interactive Map vs Parcel API

**MATCH**

The checked sources agree on:

- Address: 285 Liberty Avenue;
- Block: 3304;
- Lot: 46;
- no qualifier identified.

The Parcel API query returned exactly one record.

### Parcel API vs Other Official Parcel Source

**NOT CHECKED**

A third official parcel/property source still needs to be reviewed.

Recommended options:

- NJGIN Property Explorer / statewide parcel source;
- Jersey City Tax Assessor property search.

### Overall Parcel Identity

**PARTIAL_MATCH**

Reason:

Parcel identity is strongly supported by the Interactive Zoning Map and
Parcel API, but the planned independent official parcel/property cross-check
has not yet been completed.

### Parcel Area Discrepancy

A measurement discrepancy is present:

```text
Manual lot-description calculation:
39.49 ft × 100 ft = 3,949 SF

Parcel API shape_area:
4,072.92291354
```

This is not treated as a Block/Lot conflict.

However, the area value to use for later feasibility calculations remains
unresolved and should be investigated before relying on lot area for envelope,
coverage, FAR, or GFA calculations.

---

# 2. Zoning Identity Cross-check

| Field | Interactive Zoning Map | Zoning API | Official Zoning Map | Match |
|---|---|---|---|---|
| Zone | R-1 | R-1 | NOT CHECKED | MATCH between checked sources |
| Redevelopment Plan | None identified | replan = no | NOT CHECKED | MATCH between checked sources |
| Historic Condition | None identified in Phase 1 research stage | N/A | NOT CHECKED | NOT CHECKED |
| Overlay Zone | None identified in Phase 1 research stage | N/A | NOT CHECKED | NOT CHECKED |

---

## Zoning Identity Result

### Interactive Zoning Map vs Zoning API

**MATCH**

Evidence:

```text
Interactive Map:
R-1 Neighborhood Housing District

Zoning API:
R-1
```

The Zoning API query used the representative point returned by the matching
Parcel API record.

The API returned exactly one intersecting zoning record.

### Interactive Zoning Map vs Official Zoning Map

**NOT CHECKED**

The current Official Zoning Map still needs to be reviewed.

### Zoning API vs Official Zoning Map

**NOT CHECKED**

The current Official Zoning Map still needs to be reviewed.

### Overall Zoning Identity

**PARTIAL_MATCH**

Reason:

The Interactive Zoning Map and Zoning API agree, but the planned Official
Zoning Map cross-check has not yet been completed.

---

# 3. Redevelopment Plan Cross-check

## Checked Results

**Interactive Zoning Map:** None identified  
**Zoning API:** `replan = no`  
**Official Zoning Map / other current plan source:** NOT CHECKED

## Result

**PARTIAL_MATCH**

Reason:

The two checked sources agree that the property is not identified as a
Redevelopment Plan case, but the current official map/document cross-check is
still pending.

---

# 4. Conflict Review

**Parcel Conflict Detected:** No identity conflict detected  
**Zoning Conflict Detected:** No conflict between checked sources  
**Boundary Concern:** Unclear / not fully tested  
**Multiple Parcel Concern:** No indication from current checked sources  
**Redevelopment Plan Concern:** No conflict detected; final current-source check pending  
**Historic / Overlay Concern:** Not fully checked  
**Source Currency Concern:** Yes

### Source Currency Concern

The Parcel API and Zoning API are useful programmatic sources, but the project
inventory already treats them as sources that require cross-checking against
more current official sources.

Therefore, agreement between:

```text
Interactive Zoning Map
+
Parcel API
+
Zoning API
```

is strong evidence, but not yet the complete Phase 2 evidence chain.

---

# 5. Conflict Notes

## Parcel Area Measurement Difference

The main issue identified so far is not parcel identity but parcel area
measurement.

Checked values:

```text
Phase 1 manual calculation:
3,949 SF

Parcel API shape_area:
4,072.92291354
```

This difference should remain visible in the validation record.

It must not be silently resolved by choosing the more convenient value.

## Zoning API Polygon Area

The zoning record returned:

```text
acre = 761.733
sq_feet = 33,345,400.0
```

These values describe the zoning polygon record and must not be compared to
the subject parcel area.

---

# 6. Overall Validation Result

## Parcel Identity

**PARTIAL_MATCH**

The Interactive Zoning Map and Parcel API match on the core parcel identity,
but an independent official parcel/property cross-check is still pending.

## Zoning Identity

**PARTIAL_MATCH**

The Interactive Zoning Map and Zoning API match on R-1, but the Official
Zoning Map check is still pending.

## Redevelopment Status

**PARTIAL_MATCH**

The checked sources agree on no Redevelopment Plan indication, but a final
current official map/source confirmation is still pending.

## Regulatory Route Candidate

**BASE ZONING**

Current evidence supports the route:

```text
Address
→ Parcel
→ Block 3304 / Lot 46
→ R-1
→ No Redevelopment Plan indicated
→ Chapter 345 base-zoning route
```

## Confidence

**MEDIUM**

Reason:

The checked sources agree on the central parcel and zoning identity, but the
full cross-source process is not complete.

---

# 7. Remaining Open Items

1. Check an additional official parcel/property source.
2. Check the current Official Zoning Map.
3. Confirm whether any Historic District condition applies.
4. Confirm whether any Overlay Zone applies.
5. Investigate the difference between the 3,949 SF manual lot-area calculation
   and the Parcel API `shape_area` of 4,072.92291354.
6. Confirm that the parcel is not near a zoning or redevelopment boundary if
   later site-envelope work depends on exact boundary conditions.
