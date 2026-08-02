# Case C — API Lookup Results

## Case Information

**Case ID:** CASE-C  
**Address:** 2859 Kennedy Blvd, Jersey City, NJ  
**Case Type:** Redevelopment Plan / Internal Zone Validation  
**Phase 2 Status:** API lookup complete

### Phase 1 Manual Baseline

- Block: 10601
- Lot: 48
- Lot Description: 24.16 × 95
- Preliminary Parcel Area: approximately 2,295.2 SF
- Redevelopment Plan: Journal Square 2060 Redevelopment Plan
- Internal Regulatory District: Zone 3 — Commercial Center
- Applicable Section: Section X.C — Zone 3: Commercial Center
- Current Plan Version Used in Phase 1: amended through September 24, 2025

### Purpose

Validate whether the Parcel API and Zoning API agree with the parcel identity
and redevelopment-plan candidate identified manually during Phase 1.

Important:

The API lookup can validate parcel identity and the redevelopment-plan
candidate, but it does not independently validate the internal Zone 3
designation.

The following chain still requires map-layer and governing-plan validation:

```text
Journal Square 2060 Redevelopment Plan
→ Zone 3 — Commercial Center
→ Section X.C
```

---

# 1. Parcel API Lookup

## Source

**Dataset:** `jersey-city-parcels`

**Endpoint:**

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/jersey-city-parcels/records
```

## Query

**Block:** 10601  
**Lot:** 48  
**Query Method:** Block + Lot attribute filter

**Where Clause:**

```text
block = "10601" AND lot = "48"
```

**Request URL:**

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/jersey-city-parcels/records?where=block+%3D+%2210601%22+AND+lot+%3D+%2248%22&limit=10
```

## API Result

**HTTP Status:** 200  
**Total Records Returned:** 1

---

## Matching Record

**Address Number:** 2859  
**Street Name:** KENNEDY BLVD.  
**Block:** 10601  
**Lot:** 48  
**Qualifier:** null

**X_UID:** `0906_10601_48`  
**PAMS_PIN:** `0906_10601_48`  
**Unique ID:** `0906-106010000-000480000-00000`

**CACRES:** 0.05267425803  
**Shape Area:** 2,294.49067957  
**Shape Length:** 238.261014221

---

## Geometry

**Geometry Container:** Feature  
**Actual Geometry Type:** Polygon

**Representative Longitude:** -74.0651637664  
**Representative Latitude:** 40.7319000931

### Geometry Note

The Parcel API record contains:

```text
geo_shape.type = Feature
geo_shape.geometry.type = Polygon
```

For later GIS operations, the actual parcel geometry should be read from:

```text
geo_shape.geometry
```

---

## Parcel API Validation

**Interactive Map Address:** 2859 Kennedy Blvd  
**Parcel API Address:** 2859 KENNEDY BLVD.  
**Address Match:** MATCH

**Interactive Map Block:** 10601  
**Parcel API Block:** 10601  
**Block Match:** MATCH

**Interactive Map Lot:** 48  
**Parcel API Lot:** 48  
**Lot Match:** MATCH

**Interactive Map Qualifier:** None observed  
**Parcel API Qualifier:** null  
**Qualifier Match:** MATCH

### Overall Parcel API Match Status

**MATCH for parcel identity**

The Parcel API returned exactly one record, and its address, Block, Lot, and
qualifier condition agree with the Phase 1 Interactive Zoning Map result.

---

## Parcel Area Comparison

Phase 1 calculation:

```text
24.16 ft × 95 ft
= 2,295.2 SF
```

Parcel API:

```text
shape_area = 2,294.49067957 SF
CACRES = 0.05267425803 acres
```

### Difference

```text
2,295.2 - 2,294.49067957
≈ 0.7093 SF
```

### Interpretation

The Phase 1 dimensional calculation and Parcel API geometry area are
effectively consistent.

The difference is negligible for Phase 2 validation purposes and is likely
attributable to geometry precision or dimensional rounding.

### Current Area Resolution Status

**MATCH / VALIDATED FOR PRELIMINARY SCREENING**

This supports the Phase 1 use of approximately 2,295 SF as the parcel area for
preliminary rule-branch selection.

A survey would still govern legal dimensional analysis, but there is no
meaningful source conflict at the validation stage.

---

# 2. Zoning API Lookup

## Source

**Dataset:** `zoning-map-20181`

**Endpoint:**

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/zoning-map-20181/records
```

## Lookup Input

**Parcel Source:** Jersey City Parcel API — Case C parcel record

**Representative Longitude:** -74.0651637664  
**Representative Latitude:** 40.7319000931

**Lookup Method:** Representative point intersects zoning polygon

**Where Clause:**

```text
intersects(
    geo_shape,
    geom'POINT(-74.0651637664 40.7319000931)'
)
```

**Request URL:**

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/zoning-map-20181/records?where=intersects%28geo_shape%2C+geom%27POINT%28-74.0651637664+40.7319000931%29%27%29&limit=10
```

## API Result

**HTTP Status:** 200  
**Total Records Returned:** 1

| Result | Zone | Replan | Name | Adoption Date | Geometry |
|---|---|---|---|---|---|
| 1 | Journal Square 2060 | yes | Journal Square 2060 | 2010-08-25 | Polygon |

Additional returned values:

```text
symbol = 4
number = 82
key = 0
acre = 212.167
sq_feet = 9,241,940.0
```

**Geometry Container:** Feature  
**Actual Geometry Type:** Polygon

---

## Zoning API Validation

### Phase 1 Manual Findings

```text
Redevelopment Plan:
Journal Square 2060 Redevelopment Plan

Internal District:
Zone 3 — Commercial Center

Applicable Section:
Section X.C
```

### API Candidate Findings

```text
zone:
Journal Square 2060

replan:
yes

name:
Journal Square 2060

adpt_date:
2010-08-25

number:
82
```

### Redevelopment Plan Candidate Match

**MATCH**

The API identifies:

```text
Journal Square 2060
replan = yes
number = 82
```

which agrees with the Phase 1 finding that the parcel is located within the
Journal Square 2060 Redevelopment Plan and matches the Phase 1 plan number.

### Internal Zone Validation by API

**NOT SUFFICIENT**

The API result does not identify:

```text
Zone 3 — Commercial Center
Section X.C
```

Therefore, the following chain still requires independent validation:

```text
Journal Square 2060 Redevelopment Plan
→ Zone 3 — Commercial Center
→ Section X.C
```

---

## Plan Area Consistency Note

Phase 1 Interactive Map observation:

```text
213.42 acres
9,243,770 SF
```

Zoning API:

```text
212.167 acres
9,241,940 SF
```

### Difference

```text
Area difference:
213.42 - 212.167
= 1.253 acres
```

```text
Square-foot difference:
9,243,770 - 9,241,940
= 1,830 SF
```

### Interpretation

The plan-area values are close but not identical.

This does not create a property-level plan identity conflict because:

- the parcel point intersects exactly one API polygon;
- the API identifies Journal Square 2060;
- the Phase 1 map workflow also identifies Journal Square 2060;
- plan number 82 matches.

The area difference should remain documented as a source consistency note.

---

# 3. Preliminary API Validation Result

## Parcel Identity

**MATCH**

Evidence:

- exactly one Parcel API record returned;
- address matches;
- Block matches;
- Lot matches;
- qualifier condition is consistent.

## Parcel Area

**MATCH**

Evidence:

```text
Phase 1:
2,295.2 SF

Parcel API:
2,294.49067957 SF
```

The difference is approximately 0.71 SF.

## Redevelopment Plan Candidate

**MATCH**

Evidence:

```text
Interactive Map:
Journal Square 2060 Redevelopment Plan

Zoning API:
zone = Journal Square 2060
replan = yes
name = Journal Square 2060
number = 82
```

## Internal Zone Resolution

**NOT VALIDATED BY API ALONE**

Phase 1 identified:

```text
Zone 3 — Commercial Center
→ Section X.C
```

This still requires validation through:

- redevelopment district layer;
- Journal Square 2060 Zone Districts Map;
- governing plan document;
- Section X.C.

## Unexpected Issues

1. Plan-area values differ slightly between Interactive Map and Zoning API.
2. The Zoning API does not expose the internal Zone 3 classification.
3. A representative-point query does not replace parcel-polygon intersection
   for boundary-sensitive production logic.

## Preliminary Confidence

**HIGH for parcel identity and plan identity**  
**MEDIUM-HIGH for complete regulatory route**

## Next Step

Complete:

1. `03_source_crosscheck.md`
2. `04_conflict_analysis.md`
3. `05_regulatory_route.md`
