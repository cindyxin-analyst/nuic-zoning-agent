# Case B — Regulatory Route Validation

## Case Information

**Case ID:** CASE-B  
**Address:** 127–129 Warner Ave, Jersey City, NJ  
**Case Type:** Redevelopment Plan / Internal Zone Validation

---

# 1. Property Identity

## Phase 1 Parcel

**Address:** 127–129 Warner Ave  
**Block:** 27001  
**Lot:** 9  
**Lot Description:** 28 × 164 IRR  
**Building Description:** PAVED PARKING

## Parcel API Result

**Address:** 127-129 WARNER AVE.  
**Block:** 27001  
**Lot:** 9  
**Qualifier:** null  
**Records Returned:** 1

## Parcel Validation Status

**PARTIAL_MATCH**

Reason:

The Interactive Zoning Map and Parcel API match on the core parcel identity.

A third official parcel/property source is still pending.

### Important Area Issue

```text
Phase 1 rectangular approximation:
4,592 SF

Parcel API shape_area:
17,952.8439963 SF

Parcel API CACRES:
0.41214058761 acres
```

The parcel area remains unresolved.

This issue affects later feasibility calculations but does not change the
current regulatory-route candidate.

---

# 2. Redevelopment Framework

## Redevelopment Plan

**Jackson Hill Redevelopment Plan**

## Zoning API Evidence

```text
zone = Jackson Hill
replan = yes
name = Jackson Hill
adpt_date = 2016-09-14
number = 94
```

## Internal District

**Neighborhood Mixed Use**

## Corresponding Plan Zone

**Zone 1**

## Applicable Section

**Section IX.A — Zone 1: Neighborhood Mixed Use**

## Supporting General Section

**Section VIII — General Land Use Regulations for All Zones**

---

# 3. Regulatory Route Candidate

```text
Address
→ Parcel
→ Block 27001 / Lot 9
→ Jackson Hill Redevelopment Plan
→ Neighborhood Mixed Use
→ Zone 1
→ Section IX.A
→ Zone 1 rules
```

## Current Route Status

**PARTIAL / STRONGLY SUPPORTED**

The route is strongly supported because:

- parcel identity matches;
- Zoning API independently identifies Jackson Hill;
- Zoning API returns `replan = yes`;
- plan number 94 matches the Phase 1 map result;
- map district layer and plan document support Neighborhood Mixed Use;
- plan document crosswalk supports Zone 1;
- Section IX.A is the Zone 1 rule section.

The route is not yet upgraded to fully validated because the plan amendment
chain and current document status still require independent Phase 2
verification.

---

# 4. Why Base Zoning Lookup Is Not Sufficient

This case demonstrates:

```text
General zoning / redevelopment-plan identification
≠
final regulatory route
```

The Zoning API returns:

```text
Jackson Hill
replan = yes
```

but it does not return:

```text
Neighborhood Mixed Use
Zone 1
Section IX.A
```

Therefore, the workflow must continue:

```text
Redevelopment Plan
        ↓
Internal District
        ↓
Plan Zone
        ↓
Applicable Section
```

For this case:

```text
Jackson Hill
→ Neighborhood Mixed Use
→ Zone 1
→ Section IX.A
```

---

# 5. Relationship to Existing Phase 1 Research

Detailed manual regulation extraction and preliminary envelope analysis remain
in:

```text
case_notes.md
```

That research includes:

- permitted principal uses;
- accessory uses;
- prohibited uses;
- lot-size requirements;
- graduated height table;
- transit-proximity bonus branch;
- yard and coverage requirements;
- parking requirements;
- irregular-parcel limitation;
- oversized-lot interpretation issue;
- partial development-envelope analysis.

These rules are not duplicated here.

This file only validates whether the property has been routed to the correct
regulatory framework.

---

# 6. Current Validation Result

## Parcel Identity

**PARTIAL_MATCH**

Core identity matches; third-source parcel confirmation pending.

## Redevelopment Plan

**MATCH**

The Interactive Zoning Map, Zoning API, and plan research all identify Jackson
Hill.

## Internal District

**SUPPORTED / PARTIAL**

Map district layer and plan document support Neighborhood Mixed Use.

## Plan Zone

**SUPPORTED / PARTIAL**

Plan document crosswalk supports Zone 1.

## Document Version

**PARTIAL**

Amendment chain verification remains incomplete.

## Regulatory Route

**JACKSON HILL REDEVELOPMENT PLAN → ZONE 1 → SECTION IX.A**

## Overall Status

**PARTIAL**

## Confidence

**MEDIUM-HIGH**

---

# 7. Open Issues Affecting Route Confidence

1. Third official parcel/property source not yet checked.
2. Current official plan PDF not yet independently verified in Phase 2.
3. 2021 amendment not yet independently verified.
4. 2024 amendment not yet independently verified.
5. Additional amendment-related entries not fully inventoried.
6. GIS adoption date differs by one day from the API and plan document.
7. Interactive Map plan area differs from the Zoning API plan area.
8. Internal district boundary status should be confirmed if the parcel is near
   a district edge.
9. Historic / overlay conditions remain to be checked.

---

# 8. Issues Affecting Later Feasibility Work, Not Route Selection

These issues should remain separate from the route decision:

- exact parcel area;
- irregular geometry;
- shape factor;
- transit proximity;
- sidewalk width;
- exact front setback;
- oversized-lot interpretation;
- exact ground-floor footprint;
- exact upper-floor footprint;
- final GFA.

### Critical Revision Trigger

Because the API parcel area is approximately 17,953 SF rather than the Phase 1
4,592 SF approximation, all Phase 1 conclusions that depended on the 4,000–8,999
SF area branch should be revisited after parcel area is independently resolved.

This may affect:

- standard height category;
- transit bonus category;
- parking threshold;
- other area-dependent rules.

---

# 9. Phase 2 Case B Conclusion

Current evidence strongly supports:

```text
127–129 Warner Ave
→ Block 27001 / Lot 9
→ Jackson Hill Redevelopment Plan
→ Neighborhood Mixed Use
→ Zone 1
→ Section IX.A
```

**Current Route Status:** PARTIAL  
**Current Confidence:** MEDIUM-HIGH

The route should be upgraded to:

```text
VALIDATED
HIGH
```

only after:

- third-source parcel confirmation;
- current plan PDF verification;
- amendment-chain verification;
- internal district boundary confirmation, if necessary.

No new unit-count conclusion should be produced in this validation file.

The parcel-area discrepancy must be resolved before area-dependent feasibility
conclusions are finalized.
