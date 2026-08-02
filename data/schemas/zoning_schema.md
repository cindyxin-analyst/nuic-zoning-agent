# Zoning Dataset Schema

**Dataset ID:** `zoning-map-20181`  
**Source:** Jersey City Open Data Explore API v2.1  
**Sample file:** `data/samples/zoning_sample.json`  
**Sample total count:** 269  
**Schema basis:** One live API record collected during Phase 2 smoke testing  
**Status:** Preliminary schema for MVP research; must be validated against additional records and current map sources before production use

---

## 1. Purpose

This schema documents the fields observed in the Jersey City Zoning Map Dataset API response and identifies their role in the NUIC Zoning Feasibility Agent.

The zoning dataset supports:

```text
Validated parcel geometry
        +
Zoning polygons
        ↓
Spatial intersection
        ↓
Candidate zone
        ↓
Cross-check against current official map sources
        ↓
Regulatory text routing
```

The dataset should generate a candidate zoning classification, not a final legal feasibility conclusion.

---

## 2. Response Structure

The API response follows this top-level structure:

```json
{
  "total_count": 269,
  "results": [
    {
      "...": "zoning polygon record"
    }
  ]
}
```

Observed:

```text
total_count: 269
results: list of zoning polygon records
sample size: 1 record
```

### Important limitation

A one-record sample confirms observed fields and observed value types only.

It does not prove:

- uniqueness of field values;
- full nullability behavior;
- completeness of zone categories;
- consistency of geometry types;
- current alignment with the Interactive Zoning Map or latest Official Zoning Map.

---

## 3. Geometry Structure

The smoke-test script reported:

```text
Geometry type: Feature
```

That is the outer value:

```text
geo_shape.type = Feature
```

The actual zoning polygon geometry is:

```text
geo_shape.geometry.type = Polygon
```

Observed structure:

```json
{
  "geo_shape": {
    "type": "Feature",
    "geometry": {
      "type": "Polygon",
      "coordinates": [...]
    },
    "properties": {}
  }
}
```

### Interpretation

For actual GIS operations, use:

```text
geo_shape.geometry
```

not the outer `Feature` label.

The observed sample uses a Polygon, but future tests should check whether any zoning records use MultiPolygon or other geometry structures.

---

## 4. Core MVP Fields

| Field | Observed Type | Sample Value | Null in Sample | MVP Role | Interpretation |
|---|---|---|---|---|---|
| `zone` | string | `"R-1"` | No | Critical | Candidate zoning district code |
| `replan` | string | `"no"` | No | Important | Redevelopment-plan indicator or flag; exact value domain must be profiled |
| `geo_point_2d` | object | lon/lat object | No | Useful | Representative point for polygon |
| `geo_shape` | object | GeoJSON Feature | No | Critical | Zoning polygon container |
| `geo_shape.geometry.type` | string | `"Polygon"` | No | Critical | Actual geometry type |
| `geo_shape.geometry.coordinates` | nested array | polygon coordinates | No | Critical | Zoning polygon coordinates |
| `symbol` | integer | `1` | No | Supporting | Symbol/category code; exact semantics should be verified |
| `number` | integer | `999` | No | Supporting | Numeric code; exact semantics should be verified |
| `acre` | number | `4.8317` | No | Supporting | Polygon area in acres, based on field naming; verify metadata before calculations |
| `sq_feet` | number | `210468.0` | No | Supporting | Polygon area in square feet, based on field naming |
| `name` | null / string expected | `null` | Yes | Conditional | Name field, possibly used for some special areas |
| `adpt_date` | null / date expected | `null` | Yes | Conditional | Adoption date field where populated |
| `key` | integer | `0` | No | Supporting | Internal/key field; uniqueness and meaning must be tested |

---

## 5. Full Observed Field Inventory

| Field | Observed Type in Sample | Sample Value / Status | Preliminary Meaning | MVP Use |
|---|---|---|---|---|
| `geo_point_2d` | object | lon/lat | Representative point | Supporting |
| `geo_shape` | object | GeoJSON Feature | Zoning polygon container | Yes |
| `zone` | string | `"R-1"` | Zoning district code | Yes |
| `replan` | string | `"no"` | Redevelopment-plan indicator | Yes, but validate domain |
| `symbol` | integer | `1` | Symbol/category code | Supporting |
| `number` | integer | `999` | Numeric category/code | Supporting |
| `acre` | number | `4.8317` | Area-related field in acres | Supporting |
| `sq_feet` | number | `210468.0` | Area-related field in square feet | Supporting |
| `name` | null in sample | `null` | Name field | Conditional |
| `adpt_date` | null in sample | `null` | Adoption date | Conditional |
| `key` | integer | `0` | Key/internal identifier | Supporting / investigate |

---

## 6. Recommended MVP Normalized Zoning Object

Recommended internal structure:

```json
{
  "source": "zoning-map-20181",
  "candidate_zone": "R-1",
  "redevelopment_flag": "no",
  "source_record_key": 0,
  "centroid": {
    "lon": -74.10205666652996,
    "lat": 40.69499611733753
  },
  "geometry": {
    "type": "Polygon",
    "coordinates": []
  },
  "source_currency_note": "2018-labeled dataset",
  "cross_check_required": true,
  "confidence": "medium"
}
```

After map validation:

```json
{
  "validated_zone": "R-1",
  "validated_against": [
    "Interactive Zoning Map",
    "Official Zoning Map"
  ],
  "conflict_flag": false,
  "confidence": "high"
}
```

---

## 7. Field Interpretation Rules

### `zone`

Primary candidate zoning code.

Example:

```text
R-1
```

Do not use the zone code alone to derive:

- height;
- stories;
- FAR;
- density;
- setbacks;
- parking;
- permitted uses.

Those values must come from applicable regulatory text.

### `replan`

Observed sample:

```text
no
```

Do not assume this field is Boolean.

Treat as string until value-domain profiling is completed.

Required future test:

```text
SELECT DISTINCT replan
```

or equivalent API grouping/facet query.

Questions:

- Are values only `yes` and `no`?
- Are plan names stored elsewhere?
- Can null appear?
- Does `replan` reliably match the current Interactive Zoning Map?

### `name`

Null in the sample.

Possible use should be determined by sampling records where `name` is populated.

### `adpt_date`

Null in the sample.

Do not assume the entire dataset lacks adoption dates.

Profile:

```text
non-null count
date formats
relationship to zone or plan areas
```

---

## 8. Geometry Notes

Observed point:

```json
{
  "lon": -74.10205666652996,
  "lat": 40.69499611733753
}
```

Observed coordinate order:

```text
[longitude, latitude]
```

### Recommended spatial workflow

```text
validated parcel polygon
        ↓
intersect zoning polygons
        ↓
count intersecting zones
        ↓
calculate intersection area/share
        ↓
flag boundary or split-zone cases
```

Recommended output fields:

```text
candidate_zone
intersection_area
parcel_area
intersection_share
zone_count
boundary_flag
conflict_flag
```

---

## 9. Why the Sample Is Useful

The smoke test confirms that the API exposes the essential elements required for a programmatic zoning lookup:

- zone label;
- redevelopment-plan indicator;
- polygon geometry;
- representative point;
- polygon area-related fields.

This is sufficient to justify a later spatial-intersection experiment.

However, it is not yet sufficient to prove that the dataset is current or complete enough to be the sole zoning source.

---

## 10. Current Schema Risks

### 10.1 Dataset version risk

The project inventory records this dataset as 2018-labeled. Therefore later zoning changes may not be represented.

### 10.2 `replan` interpretation risk

The sample proves only that `"no"` is one observed value.

The complete value domain must be profiled.

### 10.3 Geometry-type risk

Observed:

```text
Feature → Polygon
```

Additional records should be checked for:

```text
MultiPolygon
invalid polygon
geometry collection
null geometry
```

### 10.4 Area-field risk

`acre` and `sq_feet` appear to describe zoning-polygon area, not parcel development capacity.

Do not confuse:

```text
zoning polygon area
```

with:

```text
parcel area
```

or:

```text
buildable area
```

### 10.5 Null-field risk

`name` and `adpt_date` are null in the one sampled record. Their meaning and use require broader profiling.

---

## 11. Recommended Next Profiling Tests

Before production development, test:

1. distinct values of `zone`;
2. distinct values of `replan`;
3. non-null count for `name`;
4. non-null count for `adpt_date`;
5. geometry-type distribution;
6. null-geometry count;
7. duplicate or overlapping polygons;
8. parcel intersecting exactly one zoning polygon;
9. parcel intersecting multiple zoning polygons;
10. a known Redevelopment Plan parcel;
11. an API result compared to the Interactive Zoning Map;
12. an API result compared to the latest Official Zoning Map.

---

## 12. MVP Field Priority

### Tier 1 — Required

```text
zone
geo_shape
replan
```

### Tier 2 — Supporting

```text
geo_point_2d
key
symbol
number
```

### Tier 3 — Use after validation

```text
name
adpt_date
acre
sq_feet
```

---

## 13. Preliminary Schema Conclusion

The zoning API is technically suitable for the MVP as a candidate zoning lookup source because it provides:

- a zoning code;
- an apparent redevelopment indicator;
- polygon geometry;
- representative coordinates;
- area-related attributes.

Recommended role:

```text
Parcel geometry
        ↓
Zoning API spatial candidate
        ↓
Interactive Map cross-check
        +
Official Zoning Map cross-check
        ↓
Validated zoning classification
        ↓
Chapter 345 or Redevelopment Plan routing
```

The API should not independently support final development-capacity or legal zoning conclusions.
