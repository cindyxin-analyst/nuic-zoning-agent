# Case B — Source Cross-check

## Case Information

**Case ID:** CASE-B  
**Address:** 127–129 Warner Ave, Jersey City, NJ  
**Case Type:** Redevelopment Plan / Internal Zone Validation  
**Phase 2 Status:** Partial cross-source validation complete

---

# 1. Parcel Identity Cross-check

| Field | Interactive Zoning Map | Parcel API | Other Official Parcel Source | Match |
|---|---|---|---|---|
| Address | 127–129 Warner Ave | 127-129 WARNER AVE. | NOT CHECKED | MATCH between checked sources |
| Block | 27001 | 27001 | NOT CHECKED | MATCH between checked sources |
| Lot | 9 | 9 | NOT CHECKED | MATCH between checked sources |
| Qualifier | None observed | null | NOT CHECKED | MATCH between checked sources |
| Lot Description | 28 × 164 IRR | No direct lot-description field | NOT CHECKED | N/A |
| Parcel Location | Confirmed manually | Point at -74.091037214, 40.701240478 | NOT CHECKED | PARTIAL — third source pending |
| Parcel Geometry | Irregular indicated by map description | Polygon | NOT CHECKED | PARTIAL |
| Parcel Area | Approx. 4,592 SF from 28 × 164 | 17,952.8439963 SF shape area | NOT CHECKED | CONFLICT / unresolved measurement basis |

---

## Parcel Identity Result

### Interactive Map vs Parcel API

**MATCH for parcel identity**

The two checked sources agree on:

- address;
- Block;
- Lot;
- qualifier condition.

The Parcel API returned exactly one parcel record.

### Parcel API vs Other Official Parcel Source

**NOT CHECKED**

Recommended third source:

- NJGIN Property Explorer / statewide parcel data; or
- Jersey City Tax Assessor property search.

### Overall Parcel Identity

**PARTIAL_MATCH**

Reason:

The core identity is strongly supported by the two checked sources, but the
planned independent official parcel/property cross-check has not yet been
completed.

---

## Parcel Area Conflict

A major area discrepancy exists:

```text
Phase 1 approximation:
28 × 164 = 4,592 SF

Parcel API:
shape_area = 17,952.8439963 SF
CACRES = 0.41214058761 acres
```

The API area and CACRES are internally consistent.

Therefore, the 4,592 SF rectangular approximation should no longer be used as
a reliable area input unless a third source confirms it.

### Current Area Status

**CONFLICT / UNRESOLVED**

### Regulatory Impact

This discrepancy may change:

- Zone 1 standard height-table category;
- parking threshold analysis;
- lot-area threshold analysis;
- preliminary development envelope assumptions.

Any Phase 1 conclusion that depended on the 4,592 SF approximation should be
treated as provisional until parcel area is resolved.

---

# 2. Redevelopment Plan Cross-check

| Field | Interactive Zoning Map | Zoning API | Plan Entry / Plan PDF | Match |
|---|---|---|---|---|
| Redevelopment Plan | Jackson Hill | Jackson Hill | Jackson Hill Redevelopment Plan | MATCH |
| Replan Flag | Plan layer identifies redevelopment plan | yes | N/A | MATCH |
| Plan Number | 94 | 94 | NOT CHECKED / N/A | MATCH between map and API |
| Adoption Date | 2016-09-13 | 2016-09-14 | 2016-09-14 | PARTIAL_MATCH — GIS date differs |
| Plan Area | 84.85 acres / 3,695,870 SF | 82.8364 acres / 3,608,340 SF | N/A / plan maps | PARTIAL_MATCH / area discrepancy |

---

## Redevelopment Plan Result

**MATCH for plan identity**

All checked sources identify the property as a Jackson Hill Redevelopment Plan
case.

The remaining discrepancies concern plan attributes, not plan identity.

### Adoption Date Note

```text
Interactive Map GIS date:
2016-09-13

Zoning API:
2016-09-14

Plan document:
2016-09-14
```

The API and plan document agree.

The one-day GIS difference remains an open source-consistency note.

### Plan Area Note

```text
Interactive Map:
84.85 acres
3,695,870 SF

Zoning API:
82.8364 acres
3,608,340 SF
```

Difference:

```text
2.0136 acres
87,530 SF
```

This may reflect different layer versions or geometry calculations.

The discrepancy should be documented but does not invalidate the parcel-level
plan match.

---

# 3. Internal District / Zone Cross-check

| Field | Interactive Map District Layer | Jackson Hill Plan Document | Zoning API | Match |
|---|---|---|---|---|
| Internal District | Neighborhood Mixed Use | Neighborhood Mixed Use | Not provided | MATCH between map and plan |
| Corresponding Zone | Zone 1 | Zone 1 | Not provided | MATCH between map and plan |
| Applicable Section | N/A | Section IX.A | N/A | MATCH based on plan crosswalk |

---

## Internal Zone Result

**MATCH between the Interactive Map district layer and plan document**

The Zoning API is not sufficient for this level of internal district
resolution.

Validated manual chain:

```text
Jackson Hill Redevelopment Plan
→ Neighborhood Mixed Use
→ Zone 1
→ Section IX.A
```

### Current Status

**SUPPORTED / PARTIAL**

Reason:

The map-layer and plan-document crosswalk agree, but Phase 2 document-version
verification is still incomplete.

---

# 4. Document Version Cross-check

| Item | Phase 1 Finding | Official Plan / Amendment Check | Status |
|---|---|---|---|
| Original Adoption | 2016-09-14 | Supported by Zoning API date; exact official adoption source still to be logged | PARTIAL |
| Amendment | 2021-05-26 | NOT YET VERIFIED IN PHASE 2 | PENDING |
| Amendment | 2024-06-12 | NOT YET VERIFIED IN PHASE 2 | PENDING |
| Current Plan Used | Amended through 2024-06-12 | Current official PDF still to be independently verified | PARTIAL |
| Separate amendment-related entries | Not fully inventoried | NOT YET COMPLETE | PENDING |

---

## Document Version Result

**PARTIAL**

Reason:

Phase 1 identified the current plan as amended through 2024-06-12, but Phase 2
has not yet independently completed the amendment-chain verification.

---

# 5. Conflict Review

**Parcel Identity Conflict Detected:** No  
**Parcel Area Conflict Detected:** Yes  
**Redevelopment Plan Conflict Detected:** No  
**Plan Attribute Discrepancy Detected:** Yes  
**Internal Zone Conflict Detected:** No between checked map/document sources  
**Document Version Conflict Detected:** No confirmed conflict; verification incomplete  
**Boundary Concern:** Unclear  
**Source Currency Concern:** Yes

---

# 6. Overall Validation Result

## Parcel Identity

**PARTIAL_MATCH**

Core parcel identity matches, but third-source confirmation is pending.

## Parcel Area

**CONFLICT / UNRESOLVED**

The rectangular approximation and API polygon area differ substantially.

## Redevelopment Plan

**MATCH**

The checked sources agree on Jackson Hill.

## Internal District / Zone

**SUPPORTED / PARTIAL**

The map district layer and plan document agree on:

```text
Neighborhood Mixed Use
→ Zone 1
```

The Zoning API does not resolve this internal level.

## Document Version

**PARTIAL**

Current plan and amendment chain still require independent Phase 2
verification.

## Regulatory Route Candidate

**JACKSON HILL REDEVELOPMENT PLAN → ZONE 1**

## Confidence

**MEDIUM-HIGH**

Reason:

Parcel identity and plan identity are strongly supported. Internal district
mapping is also supported by Phase 1 map/document research. However, area
resolution and document-version verification remain open.

---

# 7. Remaining Open Items

1. Check a third official parcel/property source.
2. Resolve parcel area using parcel geometry and another official source.
3. Verify the current Jackson Hill plan PDF.
4. Verify the 2021 amendment.
5. Verify the 2024 amendment.
6. Check whether any additional separate amendment entry affects Zone 1.
7. Confirm internal district boundary status.
8. Confirm Historic District or Overlay conditions if applicable.
9. Revisit all area-dependent Phase 1 regulatory branches after parcel area is resolved.
