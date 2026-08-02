# Case A — API Lookup Results

## Case Information

**Case ID:** CASE-A  
**Address:** 285 Liberty Avenue, Jersey City, NJ  
**Case Type:** Base Zoning Validation  
**Phase 2 Status:** API lookup complete

### Phase 1 Manual Baseline

- Block: 3304
- Lot: 46
- Base Zone: R-1 Neighborhood Housing District
- Redevelopment Plan: None identified
- Manual lot description: 39.49 ft × 100 ft
- Manual calculated lot area: approximately 3,949 SF

### Purpose

Validate whether the Jersey City Parcel API and Zoning API agree with the
manual Interactive Zoning Map findings recorded during Phase 1.

---

# 1. Parcel API Lookup

## Source

**Dataset:** `jersey-city-parcels`

**Endpoint:**

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/jersey-city-parcels/records
```

## Query

**Block:** 3304  
**Lot:** 46  
**Query Method:** Block + Lot attribute filter

**Where Clause:**

```text
block = "3304" AND lot = "46"
```

**Request URL:**

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/jersey-city-parcels/records?where=block+%3D+%223304%22+AND+lot+%3D+%2246%22&limit=10
```

## API Result

**HTTP Status:** 200  
**Total Records Returned:** 1

---

## Matching Record

**Address Number:** 285  
**Street Name:** LIBERTY AVENUE  
**Block:** 3304  
**Lot:** 46  
**Qualifier:** null

**X_UID:** `0906_3304_46`  
**PAMS_PIN:** `0906_3304_46`  
**Unique ID:** `0906-033040000-000460000-00000`

**Municipality:** Jersey City  
**Municipality Code / SSN:** 0906  
**Tax Map Sheet:** 033

**Historical Block:** 936  
**Historical Lot:** 34.A  
**Original Block:** 936  
**Original Lot:** 34.A

---

## Geometry

**Geometry Container:** Feature  
**Actual Geometry Type:** Polygon

**Representative Longitude:** -74.0591751708  
**Representative Latitude:** 40.7471603761

**API Shape Area:** 4,072.92291354  
**API Shape Length:** 280.544232267  
**CACRES:** 0.0935014443

### Geometry Note

The Parcel API record contains a GeoJSON Feature-like object:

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

**Interactive Map Address:** 285 Liberty Avenue  
**Parcel API Address:** 285 LIBERTY AVENUE  
**Address Match:** MATCH

**Interactive Map Block:** 3304  
**Parcel API Block:** 3304  
**Block Match:** MATCH

**Interactive Map Lot:** 46  
**Parcel API Lot:** 46  
**Lot Match:** MATCH

**Interactive Map Qualifier:** None observed  
**Parcel API Qualifier:** null  
**Qualifier Match:** MATCH

### Overall Parcel API Match Status

**MATCH for parcel identity**

The Parcel API returned exactly one record for Block 3304 / Lot 46, and its
address, Block, Lot, and qualifier agree with the Phase 1 Interactive Zoning
Map result.

### Area / Geometry Note

A separate measurement issue remains:

```text
Phase 1 lot description:
39.49 ft × 100 ft

Phase 1 calculated area:
3,949 SF

Parcel API shape_area:
4,072.92291354
```

This difference does not create a parcel-identity conflict because the
address, Block, and Lot all match. However, the area difference must be
investigated before using parcel area for final feasibility calculations.

Possible explanations to investigate later include:

- lot-description dimensions are approximate;
- parcel geometry is irregular;
- the GIS area field and displayed lot description use different measurement methods;
- source geometry or dimensional records are based on different survey conventions.

No conclusion should be made yet about which area value should govern a
development-capacity calculation.

---

# 2. Zoning API Lookup

## Source

**Dataset:** `zoning-map-20181`

**Endpoint:**

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/zoning-map-20181/records
```

## Lookup Input

**Parcel Source:** Jersey City Parcel API — Case A parcel record

**Representative Longitude:** -74.0591751708  
**Representative Latitude:** 40.7471603761

**Lookup Method:** Representative point intersects zoning polygon

**Where Clause:**

```text
intersects(
    geo_shape,
    geom'POINT(-74.0591751708 40.7471603761)'
)
```

**Request URL:**

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/zoning-map-20181/records?where=intersects%28geo_shape%2C+geom%27POINT%28-74.0591751708+40.7471603761%29%27%29&limit=10
```

## API Result

**HTTP Status:** 200  
**Total Records Returned:** 1  
**Result List Length:** 1

**Candidate Zone:** R-1  
**Redevelopment Flag:** no  
**Record Name:** null  
**Adoption Date:** null  
**Symbol:** 1  
**Number:** 999  
**Key:** 0

**Zoning Polygon Acreage:** 761.733  
**Zoning Polygon Square Feet:** 33,345,400.0

**Geometry Container:** Feature  
**Actual Geometry Type:** Polygon

### Important Area Note

The `acre` and `sq_feet` values in the Zoning API record describe the
zoning polygon record, not the subject parcel.

They must not be used as:

- parcel area;
- buildable area;
- lot coverage base;
- development capacity.

---

## Zoning API Validation

**Interactive Map Zone:** R-1 Neighborhood Housing District  
**Zoning API Candidate:** R-1  
**Zone Match Status:** MATCH

**Interactive Map Redevelopment Plan:** None identified  
**Zoning API Replan Value:** no  
**Redevelopment Indicator Match:** MATCH

### Overall Zoning API Match Status

**MATCH between the Interactive Zoning Map result and the Zoning API candidate**

The representative point from the validated parcel record intersects one
zoning polygon, and the returned zone is R-1. This agrees with the Phase 1
manual map result.

The API also returns:

```text
replan = no
```

which is consistent with the Phase 1 finding that no Redevelopment Plan was
identified.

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

## Zoning Identity

**MATCH between the Interactive Zoning Map and Zoning API**

Evidence:

- Interactive Map: R-1;
- Zoning API: R-1;
- Zoning API returned exactly one intersecting zoning record.

## Redevelopment Indicator

**MATCH between the Interactive Zoning Map finding and Zoning API flag**

Evidence:

- Interactive Map: no Redevelopment Plan identified;
- Zoning API: `replan = no`.

## Unexpected Issues

1. Parcel area values differ between the manual lot-description calculation
   and the Parcel API `shape_area`.
2. The Parcel API dataset is an older source and still requires a current
   official parcel/property cross-check.
3. The Zoning API result still requires comparison with the current Official
   Zoning Map before the broader zoning validation can be treated as complete.
4. Representative-point lookup is sufficient for this Phase 2 candidate test,
   but it does not replace future parcel-polygon intersection for boundary or
   split-zoning cases.

## Preliminary Confidence

**MEDIUM**

Reason:

The two API queries agree with the Phase 1 Interactive Zoning Map findings,
but the current Official Zoning Map and an additional official parcel/property
source have not yet been checked.

## Next Step

Complete `03_source_crosscheck.md` by adding:

1. another official parcel/property source;
2. the current Official Zoning Map check;
3. any historic or overlay confirmation required for the case.
