# Case C — Conflict Analysis

## Case Information

**Case ID:** CASE-C  
**Address:** 2859 Kennedy Blvd, Jersey City, NJ  
**Block:** 10601  
**Lot:** 48

---

# 1. Conflict Summary

## Conflict Detected

**No material parcel-identity or redevelopment-plan conflict detected**

## Complexity Type

Case C remains complex because the final regulatory result depends on multiple
layers and conditional site-specific rules:

- redevelopment-plan applicability;
- internal Zone 3 resolution;
- current plan version;
- parcel-size branch selection;
- sidewalk-width map;
- corner-lot bonus map;
- required retail-use map;
- site-context inputs;
- internal district boundary conditions.

The complexity is therefore a **multi-layer rule-resolution problem**, not a
basic source-identity conflict.

---

# 2. Source Results

| Source | Result | Date Checked | Source Currency | Notes |
|---|---|---|---|---|
| Interactive Zoning Map | Journal Square 2060; Zone 3 — Commercial Center | Phase 1 | Current web map at time of check | Manual map-layer workflow |
| Parcel API | 2859 KENNEDY BLVD.; Block 10601; Lot 48; 2,294.49 SF shape area | Phase 2 | Older programmatic parcel source | Identity and area consistent with Phase 1 |
| Zoning API | Journal Square 2060; replan=yes; number=82 | Phase 2 | 2018-labeled zoning dataset | Confirms plan candidate, not internal Zone 3 |
| Journal Square 2060 Plan | Zone 3 — Commercial Center; Section X.C | Phase 1 | Plan used was amended through 2025-09-24 | Current status should be logged in Phase 2 |

---

# 3. Parcel Identity Assessment

## Checked Results

```text
Interactive Map:
2859 Kennedy Blvd
Block 10601
Lot 48

Parcel API:
2859 KENNEDY BLVD.
Block 10601
Lot 48
```

## Result

**MATCH**

No parcel-identity conflict is present between checked sources.

---

# 4. Parcel Area Assessment

## Checked Results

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

## Result

**MATCH**

No meaningful parcel-area conflict is present.

This strengthens confidence in the Phase 1 selection of the 0–2,499 SF Zone 3
lot-area category.

---

# 5. Redevelopment Plan Assessment

## Checked Results

```text
Interactive Map:
Journal Square 2060 Redevelopment Plan

Zoning API:
zone = Journal Square 2060
replan = yes
name = Journal Square 2060
number = 82
```

## Result

**MATCH**

No plan-identity conflict is present.

---

# 6. Internal Zone Assessment

## Checked Results

```text
Interactive Map district layer:
Zone 3 — Commercial Center

Plan research:
Zone 3 — Commercial Center
Section X.C

Zoning API:
Does not provide internal Zone 3
```

## Result

**NO CONFLICT, BUT API IS INSUFFICIENT**

The API result does not contradict Zone 3.

It simply does not resolve the internal district level.

Correct interpretation:

```text
Journal Square 2060 API match
+
Map district layer
+
Plan zone map
+
Plan text
→ Zone 3 — Commercial Center
```

Incorrect interpretation:

```text
Journal Square 2060 API match
→ automatically assume Zone 3
```

---

# 7. Plan Area Attribute Discrepancy

## Interactive Map

```text
213.42 acres
9,243,770 SF
```

## Zoning API

```text
212.167 acres
9,241,940 SF
```

## Difference

```text
1.253 acres
1,830 SF
```

## Assessment

**MINOR SOURCE ATTRIBUTE DISCREPANCY**

The discrepancy should remain documented.

It does not affect the subject parcel's current plan identity because:

- both sources identify Journal Square 2060;
- plan number 82 matches;
- parcel point returns exactly one matching plan polygon.

Possible explanations include:

- geometry calculation differences;
- layer version differences;
- area-field calculation method differences;
- boundary updates not synchronized across systems.

---

# 8. Boundary and Special-Map Risk

## Internal District Boundary

**Status:** UNCHECKED / UNCLEAR

The current representative-point API query cannot prove that the full parcel
polygon lies entirely within one internal district.

For production logic, use:

```text
Parcel Polygon
INTERSECT
Internal District Polygon
```

if an internal district GIS layer is available.

## Corner Lot Bonus

**Status:** UNRESOLVED

The Case Notes identify Map 3 — Corner Lot Bonus Map as relevant.

Do not apply a corner-lot bonus without spatial confirmation.

## Required Retail Use

**Status:** UNRESOLVED

The Case Notes identify Map 4 — Required Retail Use Map as relevant.

Do not assume required retail frontage without map confirmation.

## Required Sidewalk Width

**Status:** UNRESOLVED**

Map 5 determines the required sidewalk width, which affects front setback.

This missing input prevents exact footprint calculation.

---

# 9. Automation Decision

## Can the Case Proceed Automatically?

**PARTIALLY**

The workflow can automatically support:

- parcel identity;
- parcel area consistency;
- redevelopment-plan identity;
- candidate regulatory route.

The workflow should stop before final footprint or GFA conclusions unless it
can resolve:

- internal Zone 3 applicability;
- current plan version;
- sidewalk-width map value;
- corner-lot bonus applicability;
- required retail-use applicability;
- parcel boundary relationship to internal district boundaries.

---

# 10. Manual Review Requirement

## Manual Review Required

**YES for final site-resolved feasibility**

## Reasons

1. Internal Zone 3 must be supported by map/document evidence.
2. Map 5 sidewalk-width value is required for exact front setback.
3. Corner-lot status is unresolved.
4. Required retail-use map applicability is unresolved.
5. Full parcel-vs-internal-zone boundary relationship is not yet tested.
6. Current plan-version status should be independently logged.

---

# 11. Confidence

## Parcel Identity

**HIGH**

## Parcel Area

**HIGH for preliminary screening**

## Redevelopment Plan

**HIGH**

## Internal Zone / Regulatory Route

**MEDIUM-HIGH**

## Exact Development Envelope

**MEDIUM / INCOMPLETE**

## Final GFA

**LOW / NOT YET SUPPORTED**

---

# 12. Conflict Analysis Conclusion

Case C does not reveal a major parcel or redevelopment-plan conflict.

Instead, it demonstrates a different type of complexity:

```text
Correct Parcel
+
Correct Plan
+
Correct Internal Zone Candidate
+
Multiple Special Maps
+
Conditional Site Inputs
→ Partial Assessment
→ Stop Before False Precision
```

The correct Agent behavior is:

```text
Known facts
+
Validated route
+
Unresolved special-map inputs
→ Partial feasibility result
→ Explicit open items
→ Human review where necessary
```

The incorrect behavior would be:

```text
Journal Square 2060 identified
→ assume Zone 3
→ assume sidewalk width
→ assume corner-lot status
→ calculate final footprint
→ output false high confidence
```
