# Case C — Source Cross-check

## Case Information

**Case ID:** CASE-C  
**Address:** 2859 Kennedy Blvd, Jersey City, NJ  
**Case Type:** Redevelopment Plan / Internal Zone Validation  
**Phase 2 Status:** Partial cross-source validation complete

---

# 1. Parcel Identity Cross-check

| Field | Interactive Zoning Map | Parcel API | Other Official Parcel Source | Match |
|---|---|---|---|---|
| Address | 2859 Kennedy Blvd | 2859 KENNEDY BLVD. | NOT CHECKED | MATCH between checked sources |
| Block | 10601 | 10601 | NOT CHECKED | MATCH between checked sources |
| Lot | 48 | 48 | NOT CHECKED | MATCH between checked sources |
| Qualifier | None observed | null | NOT CHECKED | MATCH between checked sources |
| Lot Description | 24.16 × 95 | No direct lot-description field | NOT CHECKED | N/A |
| Parcel Location | Confirmed manually | Point at -74.0651637664, 40.7319000931 | NOT CHECKED | PARTIAL — third source pending |
| Parcel Geometry | Not verified in Phase 1 | Polygon | NOT CHECKED | PARTIAL |
| Parcel Area | 2,295.2 SF calculated | 2,294.49067957 SF | NOT CHECKED | MATCH |

---

## Parcel Identity Result

### Interactive Map vs Parcel API

**MATCH**

The two checked sources agree on:

- address;
- Block;
- Lot;
- qualifier condition.

The Parcel API returned exactly one parcel record.

### Parcel Area Comparison

```text
Phase 1:
24.16 × 95 = 2,295.2 SF

Parcel API:
shape_area = 2,294.49067957 SF
```

Difference:

```text
≈ 0.7093 SF
```

### Parcel Area Result

**MATCH**

The two values are effectively consistent for preliminary validation and
rule-branch selection.

### Parcel API vs Other Official Parcel Source

**NOT CHECKED**

Recommended third source:

- NJGIN Property Explorer / statewide parcel data; or
- Jersey City Tax Assessor property search.

### Overall Parcel Identity

**PARTIAL_MATCH**

Reason:

The Interactive Zoning Map and Parcel API match strongly, but a planned third
official parcel/property source has not yet been checked.

---

# 2. Redevelopment Plan Cross-check

| Field | Interactive Zoning Map | Zoning API | Plan / Plan Document | Match |
|---|---|---|---|---|
| Redevelopment Plan | Journal Square 2060 | Journal Square 2060 | Journal Square 2060 Redevelopment Plan | MATCH |
| Replan Flag | Plan layer identifies redevelopment plan | yes | N/A | MATCH |
| Plan Number | 82 | 82 | N/A / verify if documented | MATCH |
| Adoption Date | Not recorded in current Phase 1 notes | 2010-08-25 | TO VERIFY | PENDING |
| Plan Area | 213.42 acres / 9,243,770 SF | 212.167 acres / 9,241,940 SF | N/A / plan maps | PARTIAL_MATCH |

---

## Redevelopment Plan Result

**MATCH for plan identity**

All checked sources identify the property as a Journal Square 2060
Redevelopment Plan case.

### Plan Area Note

```text
Interactive Map:
213.42 acres
9,243,770 SF

Zoning API:
212.167 acres
9,241,940 SF
```

Difference:

```text
1.253 acres
1,830 SF
```

The area attributes are not identical, but this does not invalidate the
property-level plan match.

---

# 3. Internal District / Zone Cross-check

| Field | Interactive Map District Layer | Journal Square 2060 Plan | Zoning API | Match |
|---|---|---|---|---|
| Internal District | Zone 3 — Commercial Center | Zone 3 — Commercial Center | Not provided | MATCH between map and plan |
| Corresponding Zone | Zone 3 | Zone 3 | Not provided | MATCH between map and plan |
| Applicable Section | N/A | Section X.C | N/A | MATCH based on plan crosswalk |

---

## Internal Zone Result

**MATCH between the Interactive Map district layer and governing plan research**

The Zoning API is not sufficient for this internal level.

Validated manual chain:

```text
Journal Square 2060 Redevelopment Plan
→ Zone 3 — Commercial Center
→ Section X.C
```

### Current Status

**SUPPORTED / PARTIAL**

Reason:

The map-layer and plan-document research agree, but Phase 2 should still log
the current official plan document and verify that the version used remains
the current governing version.

---

# 4. Document Version Cross-check

| Item | Phase 1 Finding | Phase 2 Official Check | Status |
|---|---|---|---|
| Current Plan Version | Amended through 2025-09-24 | NOT YET INDEPENDENTLY VERIFIED | PARTIAL |
| Applicable Zone | Zone 3 — Commercial Center | Supported by Phase 1 map/document research | PARTIAL |
| Applicable Section | Section X.C | Supported by Phase 1 plan research | PARTIAL |
| Map 2 Zone Districts Map | Used in Phase 1 research | TO LOG / VERIFY | PENDING |
| Other relevant maps | Maps 3–6 identified | TO LOG / VERIFY | PENDING |

---

## Document Version Result

**PARTIAL**

Reason:

Phase 1 identified the plan version and applicable section, but the full Phase 2
document-version verification has not yet been independently logged.

---

# 5. Conflict Review

**Parcel Identity Conflict Detected:** No  
**Parcel Area Conflict Detected:** No  
**Redevelopment Plan Conflict Detected:** No  
**Plan Area Attribute Discrepancy Detected:** Yes  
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

**MATCH**

The API geometry area supports the Phase 1 dimensional calculation.

## Redevelopment Plan

**MATCH**

The checked sources agree on Journal Square 2060.

## Internal District / Zone

**SUPPORTED / PARTIAL**

The map district layer and plan research agree on:

```text
Zone 3 — Commercial Center
→ Section X.C
```

The API does not expose this internal level.

## Document Version

**PARTIAL**

The plan version amended through 2025-09-24 was used in Phase 1, but Phase 2
current-document verification still needs to be logged.

## Regulatory Route Candidate

**JOURNAL SQUARE 2060 → ZONE 3 — COMMERCIAL CENTER → SECTION X.C**

## Confidence

**MEDIUM-HIGH**

Reason:

Parcel identity, parcel area, plan identity, and Phase 1 internal zone research
are all mutually consistent. Remaining work concerns current-document logging,
third-source parcel confirmation, and boundary/special-condition review.

---

# 7. Remaining Open Items

1. Check a third official parcel/property source.
2. Log and verify the current official Journal Square 2060 plan document.
3. Verify that the version amended through 2025-09-24 remains current.
4. Confirm the parcel is not near an internal district boundary.
5. Confirm whether Corner Lot Bonus Map conditions apply.
6. Confirm Required Retail Use Map applicability.
7. Confirm Required Sidewalk Width Map value at the parcel frontage.
8. Confirm Historic District or Overlay conditions if applicable.
