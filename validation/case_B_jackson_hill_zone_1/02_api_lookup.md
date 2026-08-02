# Case B — API Lookup Results

## Case Information

**Case ID:** CASE-B  
**Address:** 127–129 Warner Ave, Jersey City, NJ  
**Case Type:** Redevelopment Plan / Internal Zone Validation  
**Phase 2 Status:** API lookup complete

### Phase 1 Manual Baseline

- Block: 27001
- Lot: 9
- Building Description: PAVED PARKING
- Lot Description: 28 × 164 IRR
- Redevelopment Plan: Jackson Hill Redevelopment Plan
- Redevelopment District: Neighborhood Mixed Use
- Corresponding Plan Zone: Zone 1
- Applicable Section: Section IX.A — Zone 1: Neighborhood Mixed Use

### Purpose

Validate whether the Parcel API and Zoning API agree with the parcel identity
and redevelopment-plan candidate identified manually during Phase 1.

Important:

The API lookup can validate parcel identity and a redevelopment-plan candidate,
but it does not independently validate the internal redevelopment district or
Zone 1.

The following chain still requires map-layer and document cross-checking:

```text
Jackson Hill Redevelopment Plan
→ Neighborhood Mixed Use
→ Zone 1
→ Section IX.A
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

**Block:** 27001  
**Lot:** 9  
**Query Method:** Block + Lot attribute filter

**Where Clause:**

```text
block = "27001" AND lot = "9"
```

**Request URL:**

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/jersey-city-parcels/records?where=block+%3D+%2227001%22+AND+lot+%3D+%229%22&limit=10
```

## API Result

**HTTP Status:** 200  
**Total Records Returned:** 1

---

## Matching Record

**Address Number:** 127-129  
**Street Name:** WARNER AVE.  
**Block:** 27001  
**Lot:** 9  
**Qualifier:** null

**X_UID:** `0906_27001_9`  
**PAMS_PIN:** `0906_27001_9`  
**Unique ID:** `0906-270010000-000090000-00000`

**CACRES:** 0.41214058761  
**Shape Area:** 17,952.8439963  
**Shape Length:** 703.188990596

---

## Geometry

**Geometry Container:** Feature  
**Actual Geometry Type:** Polygon

**Representative Longitude:** -74.091037214  
**Representative Latitude:** 40.701240478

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

**Interactive Map Address:** 127–129 Warner Ave  
**Parcel API Address:** 127-129 WARNER AVE.  
**Address Match:** MATCH

**Interactive Map Block:** 27001  
**Parcel API Block:** 27001  
**Block Match:** MATCH

**Interactive Map Lot:** 9  
**Parcel API Lot:** 9  
**Lot Match:** MATCH

**Interactive Map Qualifier:** None observed  
**Parcel API Qualifier:** null  
**Qualifier Match:** MATCH

### Overall Parcel API Match Status

**MATCH for parcel identity**

The Parcel API returned exactly one record, and its address, Block, Lot, and
qualifier condition agree with the Phase 1 Interactive Zoning Map result.

---

## Parcel Area / Geometry Issue

Phase 1 used the displayed lot description:

```text
28 × 164 IRR
```

A simple rectangular approximation gives:

```text
28 × 164 = 4,592 SF
```

The Parcel API returned:

```text
shape_area = 17,952.8439963
CACRES = 0.41214058761
```

The CACRES value is broadly consistent with the API shape area because:

```text
0.41214058761 acres × 43,560 SF/acre
≈ 17,952.84 SF
```

### Interpretation

This is a major discrepancy.

It should not be treated as a minor rounding difference.

Possible explanations to investigate include:

- the displayed `28 × 164 IRR` lot description does not represent the full
  irregular polygon;
- the lot has a wider or expanded rear portion;
- the map panel displays simplified frontage/depth dimensions;
- the API geometry represents the legal parcel footprint more completely;
- the Phase 1 rectangular approximation is not appropriate for this parcel.

### Current Area Resolution Status

**UNRESOLVED**

The 4,592 SF approximation should not be used as the governing parcel area for:

- height-table branch selection;
- parking threshold analysis;
- lot-size threshold analysis;
- density or capacity analysis;
- footprint or GFA estimation.

A third official parcel/property source and/or parcel geometry review is
required before area-dependent regulatory branches are finalized.

---

# 2. Zoning API Lookup

## Source

**Dataset:** `zoning-map-20181`

**Endpoint:**

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/zoning-map-20181/records
```

## Lookup Input

**Parcel Source:** Jersey City Parcel API — Case B parcel record

**Representative Longitude:** -74.091037214  
**Representative Latitude:** 40.701240478

**Lookup Method:** Representative point intersects zoning polygon

**Where Clause:**

```text
intersects(
    geo_shape,
    geom'POINT(-74.091037214 40.701240478)'
)
```

**Request URL:**

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/zoning-map-20181/records?where=intersects%28geo_shape%2C+geom%27POINT%28-74.091037214+40.701240478%29%27%29&limit=10
```

## API Result

**HTTP Status:** 200  
**Total Records Returned:** 1

| Result | Zone | Replan | Name | Adoption Date | Geometry |
|---|---|---|---|---|---|
| 1 | Jackson Hill | yes | Jackson Hill | 2016-09-14 | Polygon |

Additional returned values:

```text
symbol = 2
number = 94
key = 0
acre = 82.8364
sq_feet = 3,608,340.0
```

**Geometry Container:** Feature  
**Actual Geometry Type:** Polygon

---

## Zoning API Validation

### Phase 1 Manual Findings

```text
Redevelopment Plan:
Jackson Hill Redevelopment Plan

Internal District:
Neighborhood Mixed Use

Plan Zone:
Zone 1
```

### API Candidate Findings

```text
zone:
Jackson Hill

replan:
yes

name:
Jackson Hill

adpt_date:
2016-09-14
```

### Redevelopment Plan Candidate Match

**MATCH**

The API identifies:

```text
Jackson Hill
replan = yes
```

which agrees with the Phase 1 manual finding that the parcel is located within
the Jackson Hill Redevelopment Plan.

### Internal Zone Validation by API

**NOT SUFFICIENT**

The API result does not identify:

```text
Neighborhood Mixed Use
Zone 1
Section IX.A
```

Therefore, the following chain still requires independent validation:

```text
Jackson Hill Redevelopment Plan
→ Neighborhood Mixed Use
→ Zone 1
→ Section IX.A
```

---

## Plan Attribute Consistency Notes

### Adoption Date

Phase 1 Interactive Map observation:

```text
GIS Date Adopted:
2016-09-13
```

Zoning API:

```text
adpt_date:
2016-09-14
```

Plan document:

```text
Original Adoption:
2016-09-14
```

### Current Interpretation

The Zoning API adoption date matches the plan document date.

The one-day difference remains between the Phase 1 GIS layer observation and
the API/plan document.

This should be retained as a source-consistency note.

---

### Plan Area

Phase 1 Interactive Map observation:

```text
84.85 acres
3,695,870 SF
```

Zoning API:

```text
82.8364 acres
3,608,340 SF
```

### Current Interpretation

The plan-area values do not match exactly.

Difference:

```text
84.85 - 82.8364 = 2.0136 acres
```

and approximately:

```text
3,695,870 - 3,608,340 = 87,530 SF
```

Possible causes include:

- different GIS layer versions;
- plan-boundary edits;
- geometry calculation method differences;
- map layer and Open Data dataset not being synchronized.

This discrepancy does not invalidate the property-level plan match, because
the subject parcel point is returned inside the Jackson Hill polygon and the
Interactive Map also identifies Jackson Hill.

However, it reinforces the need for current boundary and plan-document review.

---

# 3. Preliminary API Validation Result

## Parcel Identity

**MATCH**

Evidence:

- one Parcel API record returned;
- address matches;
- Block matches;
- Lot matches;
- qualifier condition is consistent.

## Zoning / Redevelopment Candidate

**MATCH**

Evidence:

```text
Interactive Map:
Jackson Hill Redevelopment Plan

Zoning API:
zone = Jackson Hill
replan = yes
name = Jackson Hill
```

## Internal Zone Resolution

**NOT VALIDATED BY API ALONE**

Phase 1 identified:

```text
Neighborhood Mixed Use
→ Zone 1
```

This must still be verified through:

- redevelopment district layer;
- plan land-use map;
- plan text crosswalk;
- Section IX.A.

## Unexpected Issues

1. Parcel area discrepancy:
   4,592 SF rectangular approximation vs 17,952.8439963 SF API shape area.
2. GIS adoption date differs by one day from the Zoning API and plan document.
3. Interactive Map plan area differs from the Zoning API plan area.
4. API does not resolve the internal redevelopment district or Zone 1.

## Preliminary Confidence

**MEDIUM-HIGH**

Reason:

Parcel identity and redevelopment-plan identity are strongly supported by the
checked sources. However, area-dependent regulatory branches and the internal
district/zone route still require additional verification.

## Next Step

Complete:

1. `03_source_crosscheck.md`
2. `04_plan_resolution.md`
3. `05_regulatory_route.md`
