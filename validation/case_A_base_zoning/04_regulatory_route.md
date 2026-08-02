# Case A — Regulatory Route Validation

## Case Information

**Case ID:** CASE-A  
**Address:** 285 Liberty Avenue, Jersey City, NJ  
**Case Type:** Base Zoning Validation  
**Phase 2 Status:** Regulatory route supported by checked sources; final current-source checks pending

---

# 1. Property Identity

## Address

285 Liberty Avenue, Jersey City, NJ

## Parcel Identifiers

**Block:** 3304  
**Lot:** 46  
**Qualifier:** None observed / null

## Parcel Validation Status

**PARTIAL_MATCH**

Reason:

The Interactive Zoning Map and Parcel API agree on the address, Block, Lot,
and qualifier condition.

However, the planned additional official parcel/property source has not yet
been checked.

## Supporting Sources Reviewed

1. Jersey City Interactive Zoning Map — Phase 1 manual result
2. Jersey City Parcel API — Phase 2 Block/Lot query
3. Additional official parcel/property source — NOT CHECKED

---

# 2. Geographic Classification

## Base Zone

**R-1 Neighborhood Housing District**

## Zoning Validation Status

**PARTIAL_MATCH**

Evidence:

```text
Interactive Zoning Map:
R-1 Neighborhood Housing District

Zoning API:
R-1
```

The checked sources agree.

The current Official Zoning Map has not yet been checked.

## Redevelopment Plan

**None identified in checked sources**

Evidence:

```text
Interactive Zoning Map:
None identified

Zoning API:
replan = no
```

## Redevelopment Plan Validation Status

**PARTIAL_MATCH**

Reason:

The checked sources agree, but the current official map/source check is still
pending.

## Historic District

**Not identified in Phase 1 research stage**

**Historic Status:** NOT FULLY CONFIRMED

## Overlay Zone

**Not identified in Phase 1 research stage**

**Overlay Status:** NOT FULLY CONFIRMED

---

# 3. Regulatory Route Decision

## Current Route Candidate

**Chapter 345 Base Zoning Workflow**

## Applicable District

**R-1 Neighborhood Housing District**

## Relevant Section

**§ 345-41 — R-1 Neighborhood Housing District**

## Current Route Status

**PARTIAL / SUPPORTED BY CHECKED SOURCES**

The checked evidence supports the base-zoning route, but final Phase 2 route
validation should wait until:

1. the current Official Zoning Map is checked;
2. an additional official parcel/property source is checked;
3. historic and overlay conditions are confirmed.

---

# 4. Route Validation Logic

The checked source chain currently supports:

```text
285 Liberty Avenue
        ↓
Block 3304 / Lot 46
        ↓
Parcel API identity match
        ↓
Interactive Zoning Map = R-1
        ↓
Zoning API = R-1
        ↓
Interactive Map = no Redevelopment Plan identified
        ↓
Zoning API = replan "no"
        ↓
Base Zoning Route Candidate
        ↓
Chapter 345
        ↓
§ 345-41
```

No checked source currently indicates a conflicting zoning district or
Redevelopment Plan route.

---

# 5. Relationship to Existing Phase 1 Research

Detailed manual regulation extraction and preliminary development-envelope
analysis remain documented in:

```text
case_notes.md
```

That Phase 1 analysis includes:

- governing R-1 regulatory framework;
- permitted-use review;
- lot-size category selection;
- height and story limits;
- rear-yard calculation;
- lot coverage;
- parking requirement analysis;
- unresolved front-yard condition;
- unresolved side-yard rule branch;
- partial preliminary envelope analysis.

These analyses are not duplicated in this file.

The purpose of this file is narrower:

> Validate whether the property has been routed to the correct regulatory
> framework after Phase 2 source comparison.

---

# 6. Regulatory Route Validation Result

## Status

**PARTIAL**

## Confidence

**MEDIUM**

## Reason

The current evidence chain is internally consistent:

- address matches;
- Block matches;
- Lot matches;
- Parcel API returns exactly one matching parcel record;
- Interactive Zoning Map returns R-1;
- Zoning API returns R-1;
- Interactive Map identifies no Redevelopment Plan;
- Zoning API returns `replan = no`.

However, the validation is not yet complete because:

- the current Official Zoning Map has not been checked;
- an additional official parcel/property source has not been checked;
- Historic District status has not been fully confirmed;
- Overlay Zone status has not been fully confirmed.

---

# 7. Parcel Area Issue Relevant to Later Feasibility Work

The route decision itself is not affected by the current area discrepancy.

However, future dimensional or capacity analysis must resolve:

```text
Phase 1 manual area:
3,949 SF

Parcel API shape_area:
4,072.92291354
```

Until resolved, the project should avoid presenting a single parcel-area value
as definitively validated for:

- lot coverage calculation;
- FAR calculation;
- GFA calculation;
- density calculation;
- unit-capacity calculation.

The existing Phase 1 calculations may remain documented as preliminary
calculations based on the displayed lot description.

---

# 8. Remaining Issues

1. Check the current Official Zoning Map.
2. Check an additional official parcel/property source.
3. Confirm Historic District status.
4. Confirm Overlay Zone status.
5. Investigate parcel-area measurement differences.
6. Confirm boundary conditions if later GIS work indicates proximity to a
   zoning or redevelopment boundary.

---

# 9. Phase 2 Case A Conclusion

The current Phase 2 evidence supports the following regulatory route:

```text
Address
→ Parcel
→ Block 3304 / Lot 46
→ R-1 Neighborhood Housing District
→ No Redevelopment Plan indicated by checked sources
→ Chapter 345 Base Zoning Workflow
→ § 345-41
```

**Current Route Status:** PARTIAL  
**Current Confidence:** MEDIUM

The route should be upgraded to `VALIDATED` only after the remaining official
map and parcel/property cross-checks are completed.

No new unit-count conclusion is produced in this validation file.

Detailed feasibility analysis remains in `case_notes.md`.
