# Case B — Redevelopment Plan Resolution

## Case Information

**Case ID:** CASE-B  
**Address:** 127–129 Warner Ave, Jersey City, NJ  
**Block:** 27001  
**Lot:** 9

---

# 1. Plan Identification

## Interactive Map Finding

**Redevelopment Plan:** Jackson Hill Redevelopment Plan  
**Plan Number:** 94  
**GIS Adoption Date:** 2016-09-13  
**Displayed Plan Area:** 84.85 acres  
**Displayed Plan Area:** 3,695,870 SF

## Zoning API Finding

**Zone:** Jackson Hill  
**Replan:** yes  
**Name:** Jackson Hill  
**Adoption Date:** 2016-09-14  
**Number:** 94  
**API Plan Area:** 82.8364 acres  
**API Plan Area:** 3,608,340 SF

## Plan Document Finding

**Document Name:** Jackson Hill Redevelopment Plan  
**Document Type:** Redevelopment Plan  
**Original Adoption:** 2016-09-14  
**Current Document Used in Phase 1:** Amended through 2024-06-12

## Plan Identification Status

**MATCH for plan identity**

All checked sources support:

```text
Jackson Hill Redevelopment Plan
```

---

# 2. Internal District Resolution

## Interactive Map District Layer

**Redevelopment District:** Neighborhood Mixed Use

## Plan Document Crosswalk

**Neighborhood Mixed Use → Zone 1**

## Applicable Section

**Section IX.A — Zone 1: Neighborhood Mixed Use**

## Internal District Status

**SUPPORTED / PARTIAL**

The Phase 1 manual workflow produced:

```text
Parcel
→ Jackson Hill Redevelopment Plan
→ Neighborhood Mixed Use
→ Zone 1
→ Section IX.A
```

The Zoning API independently confirms Jackson Hill plan applicability but does
not expose the internal district or Zone 1.

Therefore, internal district resolution still depends on:

1. redevelopment district layer;
2. plan land-use map;
3. plan text crosswalk;
4. Section IX.A.

---

# 3. Document Chain

## Known Phase 1 Chain

| Document Event | Date | Current Status |
|---|---|---|
| Original Adoption | 2016-09-14 | SUPPORTED by API and plan document |
| Amendment | 2021-05-26 | IDENTIFIED in Phase 1, not yet independently verified in Phase 2 |
| Amendment | 2024-06-12 | IDENTIFIED in Phase 1, not yet independently verified in Phase 2 |
| Current Plan Used | Amended through 2024-06-12 | IDENTIFIED, current official PDF still to be verified |

---

# 4. Date Discrepancy Log

## Observed Difference

```text
Interactive Map GIS date:
2016-09-13

Zoning API adoption date:
2016-09-14

Plan document adoption date:
2016-09-14
```

## Treatment

**STATUS: OPEN SOURCE-CONSISTENCY NOTE**

The Zoning API and plan document agree.

The one-day difference remains in the GIS layer observation.

The project should distinguish:

```text
GIS attribute date
≠
plan adoption date
≠
amendment adoption date
≠
portal metadata modified date
```

Do not silently normalize these values.

---

# 5. Plan Area Discrepancy Log

## Observed Values

```text
Interactive Map:
84.85 acres
3,695,870 SF

Zoning API:
82.8364 acres
3,608,340 SF
```

## Difference

```text
2.0136 acres
87,530 SF
```

## Treatment

**STATUS: OPEN GIS SOURCE-CONSISTENCY NOTE**

Possible explanations include:

- different boundary versions;
- map-layer edits;
- geometry recalculation;
- Open Data dataset not synchronized with the current web map;
- inclusion/exclusion of certain geometry areas.

This discrepancy does not invalidate the parcel-level plan match.

However, plan boundary should be checked using the current official plan maps
and current interactive layer before building any boundary-sensitive logic.

---

# 6. Amendment Resolution

## Amendment Table

| Amendment / Event | Date | Official Source | Relevant to Zone 1? | Incorporated? | Status |
|---|---|---|---|---|---|
| Original adoption | 2016-09-14 | Zoning API + Phase 1 plan document | Yes | N/A | SUPPORTED |
| Amendment | 2021-05-26 | TO VERIFY | TO VERIFY | TO VERIFY | PENDING |
| Amendment | 2024-06-12 | TO VERIFY | TO VERIFY | TO VERIFY | PENDING |

Add any additional amendment-related Open Data entry discovered during Phase 2.

## Required Question

For every amendment-related entry, determine:

```text
Does this amendment apply to:
- the entire plan?
- Zone 1?
- a specific use category?
- a specific map area?
- a specific section only?
```

Do not treat an amendment as parcel-applicable merely because its title
contains "Jackson Hill Redevelopment Plan."

---

# 7. Document Resolution Decision

## Current Status

**PARTIAL**

## Confidence

**MEDIUM-HIGH**

## Reason

The current evidence supports:

- Jackson Hill plan identity;
- plan number 94;
- original adoption date of 2016-09-14;
- Phase 1 internal district crosswalk;
- Zone 1 / Section IX.A route.

However, Phase 2 still must verify:

1. the current official plan PDF;
2. the 2021 amendment;
3. the 2024 amendment;
4. any separate amendment-related entries;
5. whether all relevant changes are incorporated into the current plan document.

---

# 8. Documents Used

## Phase 1

1. Jackson Hill Redevelopment Plan
2. Plan document described as amended through 2024-06-12
3. Section IX.A — Zone 1: Neighborhood Mixed Use
4. Section VIII — General Land Use Regulations for All Zones
5. Map 1 — Boundary Map
6. Map 2 — Land Use Map
7. Map 3 — Acquisition Map, if relevant

## Phase 2 Evidence

1. Parcel API response
2. Zoning API response
3. Current official plan PDF — PENDING verification
4. Amendment sources — PENDING verification

---

# 9. Plan Resolution Conclusion

Current evidence supports:

```text
127–129 Warner Ave
→ Block 27001 / Lot 9
→ Jackson Hill Redevelopment Plan
→ Neighborhood Mixed Use
→ Zone 1
→ Section IX.A
```

**Current Plan Resolution Status:** PARTIAL  
**Current Confidence:** MEDIUM-HIGH

Upgrade to:

```text
VERIFIED
HIGH
```

only after the current plan PDF and amendment chain are independently
confirmed.
