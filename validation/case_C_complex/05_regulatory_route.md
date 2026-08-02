# Case C — Regulatory Route Validation

## Case Information

**Case ID:** CASE-C  
**Address:** 2859 Kennedy Blvd, Jersey City, NJ  
**Case Type:** Redevelopment Plan / Internal Zone Validation

---

# 1. Property Identity

## Phase 1 Parcel

**Address:** 2859 Kennedy Blvd  
**Block:** 10601  
**Lot:** 48  
**Lot Description:** 24.16 × 95

## Parcel API Result

**Address:** 2859 KENNEDY BLVD.  
**Block:** 10601  
**Lot:** 48  
**Qualifier:** null  
**Records Returned:** 1

## Parcel Validation Status

**PARTIAL_MATCH**

Reason:

The Interactive Zoning Map and Parcel API match on the core parcel identity.

A third official parcel/property source is still pending.

---

# 2. Parcel Area Validation

## Phase 1

```text
24.16 × 95
= 2,295.2 SF
```

## Parcel API

```text
shape_area = 2,294.49067957 SF
CACRES = 0.05267425803 acres
```

## Result

**MATCH**

The difference is approximately 0.71 SF.

This strongly supports the Phase 1 use of approximately 2,295 SF for
preliminary lot-area branch selection.

---

# 3. Redevelopment Framework

## Redevelopment Plan

**Journal Square 2060 Redevelopment Plan**

## Zoning API Evidence

```text
zone = Journal Square 2060
replan = yes
name = Journal Square 2060
adpt_date = 2010-08-25
number = 82
```

## Internal District

**Zone 3 — Commercial Center**

## Applicable Section

**Section X.C — Zone 3: Commercial Center**

## Current Plan Version Used in Phase 1

**Amended through September 24, 2025**

---

# 4. Regulatory Route Candidate

```text
Address
→ Parcel
→ Block 10601 / Lot 48
→ Journal Square 2060 Redevelopment Plan
→ Zone 3 — Commercial Center
→ Section X.C
→ Zone 3 rules
```

## Current Route Status

**PARTIAL / STRONGLY SUPPORTED**

The route is strongly supported because:

- parcel identity matches;
- parcel area is internally consistent across sources;
- Zoning API independently identifies Journal Square 2060;
- Zoning API returns `replan = yes`;
- plan number 82 matches the Phase 1 map result;
- Phase 1 map and plan research support Zone 3 — Commercial Center;
- Section X.C is identified as the applicable Zone 3 section.

The route is not yet upgraded to fully validated because:

- third-source parcel confirmation is pending;
- current official plan-version status should be independently logged;
- internal-zone boundary status is not yet tested with parcel geometry;
- special maps still control unresolved site-specific conditions.

---

# 5. Why Redevelopment Plan Identification Is Not Sufficient

The Zoning API returns:

```text
Journal Square 2060
replan = yes
```

but it does not return:

```text
Zone 3 — Commercial Center
Section X.C
```

Therefore:

```text
Redevelopment Plan Match
≠
Final Internal Zone Resolution
```

The workflow must continue:

```text
Redevelopment Plan
        ↓
Internal Zone Map
        ↓
Zone 3 — Commercial Center
        ↓
Plan Document
        ↓
Section X.C
```

---

# 6. Relationship to Existing Phase 1 Research

Detailed manual regulation extraction and preliminary envelope analysis remain
in:

```text
case_notes.md
```

That research includes:

- permitted and prohibited uses;
- parcel area;
- Zone 3 lot-size standards;
- 0–2,499 SF height category;
- 3 stories / 34 ft maximum;
- upper-floor rear stepback;
- parking prohibition for lots under 60 ft in width;
- unresolved sidewalk-width input;
- unresolved front setback;
- partial development-envelope analysis.

These rules are not duplicated here.

This file only validates whether the property has been routed to the correct
regulatory framework.

---

# 7. Current Validation Result

## Parcel Identity

**PARTIAL_MATCH**

Core identity matches; third-source parcel confirmation pending.

## Parcel Area

**MATCH**

Phase 1 dimensions and API geometry area are effectively consistent.

## Redevelopment Plan

**MATCH**

The Interactive Zoning Map and Zoning API agree on Journal Square 2060.

## Internal District

**SUPPORTED / PARTIAL**

Phase 1 map and plan research support Zone 3 — Commercial Center.

## Applicable Section

**SUPPORTED / PARTIAL**

Section X.C is identified as the applicable Zone 3 section.

## Document Version

**PARTIAL**

Phase 1 used a plan amended through 2025-09-24, but Phase 2 should
independently log and verify the current official plan version.

## Regulatory Route

**JOURNAL SQUARE 2060 → ZONE 3 — COMMERCIAL CENTER → SECTION X.C**

## Overall Status

**PARTIAL**

## Confidence

**MEDIUM-HIGH**

---

# 8. Open Issues Affecting Route Confidence

1. Third official parcel/property source not yet checked.
2. Current official Journal Square 2060 plan version not yet independently logged in Phase 2.
3. Full parcel polygon vs internal Zone 3 boundary relationship not yet tested.
4. Corner Lot Bonus Map applicability unresolved.
5. Required Retail Use Map applicability unresolved.
6. Required Sidewalk Width Map value unresolved.
7. Historic / overlay conditions remain to be checked.

---

# 9. Issues Affecting Later Feasibility Work, Not Route Selection

These issues should remain separate from the route decision:

- exact required sidewalk width;
- existing sidewalk width;
- exact front setback;
- corner-lot bonus applicability;
- required retail frontage applicability;
- exact ground-floor footprint;
- exact upper-floor footprint;
- final GFA.

These may affect feasibility calculations without changing the regulatory route.

---

# 10. Phase 2 Case C Conclusion

Current evidence strongly supports:

```text
2859 Kennedy Blvd
→ Block 10601 / Lot 48
→ Journal Square 2060 Redevelopment Plan
→ Zone 3 — Commercial Center
→ Section X.C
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
- current plan-version verification;
- internal-zone boundary confirmation, if needed;
- special-map applicability checks.

No new final footprint or GFA conclusion should be produced in this validation
file until the sidewalk-width and other site-specific conditions are resolved.

Case C demonstrates that a case can have strong source agreement while still
requiring stop conditions because the final feasibility result depends on
special maps and missing site-context inputs.
