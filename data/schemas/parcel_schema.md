# Parcel Dataset Schema

**Dataset ID:** `jersey-city-parcels`  
**Source:** Jersey City Open Data Explore API v2.1  
**Sample file:** `data/samples/parcel_sample.json`  
**Sample total count:** 55,341  
**Schema basis:** One live API record collected during Phase 2 smoke testing  
**Status:** Preliminary schema for MVP research; must be validated against additional records before production use

---

## 1. Purpose

This schema documents the fields observed in the Jersey City Parcel Dataset API response and identifies which fields are relevant to the NUIC Zoning Feasibility Agent MVP.

The parcel dataset supports:

```text
Address / location
        ↓
Candidate parcel
        ↓
Block + Lot + Qualifier
        ↓
Parcel geometry
        ↓
Cross-check
        ↓
Zoning / plan spatial analysis
```

This schema is intentionally based on the actual smoke-test response rather than assumed documentation.

---

## 2. Response Structure

The API response follows this top-level structure:

```json
{
  "total_count": 55341,
  "results": [
    {
      "...": "parcel record"
    }
  ]
}
```

Observed:

```text
total_count: 55341
results: list of parcel records
sample size: 1 record
```

### Important limitation

A one-record sample can confirm that a field exists and reveal its observed value type, but it cannot prove:

- that the field is always populated;
- that the field always uses the same type;
- that the field is unique;
- that values are complete or current;
- that nullability behavior is consistent across all 55,341 records.

---

## 3. Geometry Structure

The smoke-test script reported:

```text
Geometry type: Feature
```

That refers to the outer `geo_shape.type`.

The actual spatial geometry is nested as:

```text
geo_shape.type = Feature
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

For spatial analysis:

- `geo_shape` is a GeoJSON Feature-like object;
- `geo_shape.geometry` contains the actual geometry;
- the observed actual geometry type is `Polygon`;
- future code should read `geo_shape.geometry.type`, not only `geo_shape.type`.

Do not assume every parcel record is necessarily a simple Polygon until more records are checked. MultiPolygon or geometry edge cases should be tested later.

---

## 4. Core MVP Fields

| Field | Observed Type | Sample Value | Null in Sample | MVP Role | Interpretation |
|---|---|---|---|---|---|
| `block` | string | `"19603"` | No | Critical | Current parcel block identifier used by this dataset |
| `lot` | string | `"23"` | No | Critical | Current parcel lot identifier used by this dataset |
| `qual` | null / string expected | `null` | Yes | Important | Parcel qualifier; may matter for condo or qualified parcel records |
| `geo_point_2d` | object | lon/lat object | No | Useful | Representative point for quick spatial lookup or display |
| `geo_shape` | object | GeoJSON Feature | No | Critical | Parcel boundary container |
| `geo_shape.geometry.type` | string | `"Polygon"` | No | Critical | Actual geometry type |
| `geo_shape.geometry.coordinates` | nested array | polygon coordinates | No | Critical | Parcel polygon coordinates |
| `hadd` | string | `"ARLINGTON AVE."` | No | Important | Street-name component in sample |
| `hnum` | string | `"313-315"` | No | Important | House-number component in sample |
| `x_uid` | string | `"0906_19603_23"` | No | Important | Composite parcel identifier |
| `pams_pin` | string | `"0906_19603_23"` | No | Important | PAMS-style parcel identifier |
| `uniqueid` | string | `"0906-196030000-000230000-00000"` | No | Important | Long-form unique parcel identifier |
| `shape_area` | number | `5519.48207281` | No | Useful | Stored polygon area measure; unit must be confirmed before business use |
| `shape_leng` | number | `314.329853202` | No | Useful | Stored polygon perimeter/length measure; unit must be confirmed |
| `cacres` | number | `0.12670987311` | No | Useful | Acreage-related value in sample; exact semantic definition should be verified |
| `imagefile` | string URL | tax-map PDF URL | No | Supporting | Link to tax map sheet PDF |
| `mapshtno` | string | `"196"` | No | Supporting | Tax map sheet number |

---

## 5. Full Observed Field Inventory

| Field | Observed Type in Sample | Sample Value / Status | Preliminary Meaning | MVP Use |
|---|---|---|---|---|
| `geo_point_2d` | object | lon/lat | Representative parcel point | Yes |
| `geo_shape` | object | GeoJSON Feature | Parcel geometry container | Yes |
| `mun` | string | `"Jersey City"` | Municipality | Supporting |
| `ssn` | string | `"0906"` | Municipality/state-system code | Supporting |
| `block` | string | `"19603"` | Parcel block | Yes |
| `lot` | string | `"23"` | Parcel lot | Yes |
| `macres` | null in sample | `null` | Acreage-related field; verify definition | No / investigate |
| `qual` | null in sample | `null` | Parcel qualifier | Yes when present |
| `cacres` | number | `0.12670987311` | Acreage-related field; verify definition | Supporting |
| `mapshtno` | string | `"196"` | Tax map sheet number | Supporting |
| `imagefile` | string URL | tax map PDF | Tax map image/PDF link | Supporting |
| `pcode` | null in sample | `null` | Code field; verify definition | No / investigate |
| `notes` | null in sample | `null` | Notes | Supporting |
| `mcode` | string | `"0"` | Code field; verify definition | No / investigate |
| `hblock` | string | `"1964"` | Historical block field | Supporting |
| `hlot` | string | `"11.99"` | Historical lot field | Supporting |
| `oblock` | string | `"1964"` | Original/legacy block field | Supporting |
| `olot` | string | `"11.99"` | Original/legacy lot field | Supporting |
| `datasource` | null in sample | `null` | Source reference | Supporting |
| `sourcedate` | null in sample | `null` | Source date | Supporting |
| `x_uid` | string | `"0906_19603_23"` | Composite parcel identifier | Yes |
| `status` | null in sample | `null` | Status field | Investigate |
| `exempt1` | null in sample | `null` | Exemption-related field | Not MVP |
| `exempt2` | null in sample | `null` | Exemption-related field | Not MVP |
| `other1` | null in sample | `null` | Other attribute | Not MVP |
| `other2` | null in sample | `null` | Other attribute | Not MVP |
| `other3` | null in sample | `null` | Other attribute | Not MVP |
| `wo` | null in sample | `null` | Work/order reference; verify | Not MVP |
| `uniqueid` | string | long-form ID | Unique parcel identifier | Yes |
| `pams_pin` | string | `"0906_19603_23"` | PAMS parcel PIN | Yes |
| `hadd` | string | `"ARLINGTON AVE."` | Street name | Yes |
| `hnum` | string | `"313-315"` | House number or range | Yes |
| `shape_leng` | number | `314.329853202` | Geometry length/perimeter field | Supporting |
| `shape_area` | number | `5519.48207281` | Geometry area field | Supporting |
| `linkingid` | number | `30003.0` | Linking identifier | Supporting |
| `rvalue` | null in sample | `null` | Unknown value field | Investigate |

---

## 6. Recommended MVP Normalized Parcel Object

The API response should eventually be normalized into a smaller internal structure.

Recommended shape:

```json
{
  "source": "jersey-city-parcels",
  "source_record_id": "0906_19603_23",
  "municipality": "Jersey City",
  "block": "19603",
  "lot": "23",
  "qualifier": null,
  "address_number": "313-315",
  "street_name": "ARLINGTON AVE.",
  "pams_pin": "0906_19603_23",
  "unique_id": "0906-196030000-000230000-00000",
  "centroid": {
    "lon": -74.0718640939,
    "lat": 40.7121497458
  },
  "geometry": {
    "type": "Polygon",
    "coordinates": []
  },
  "cross_check_required": true
}
```

### Why normalize?

The raw dataset contains many historical, administrative, null, or unclear fields. The MVP should preserve raw source data but expose only the fields required by the agent workflow.

Recommended approach:

```text
raw API record
        ↓
source-specific parser
        ↓
normalized parcel object
        ↓
cross-check
        ↓
validated parcel object
```

---

## 7. Field Interpretation Rules

### Block and Lot

Treat as strings.

Do not cast to integer or float because values may contain:

- leading zeros;
- decimals;
- suffixes;
- formatting needed for exact source matching.

### Qualifier

Do not drop the field just because the smoke-test record is null.

A later API example may contain a qualifier such as:

```text
C0206
```

Therefore:

```text
block + lot
```

may be insufficient for every record.

Safer identity logic:

```text
block + lot + qualifier
```

when qualifier is present.

### Address

The dataset separates:

```text
hnum
hadd
```

The MVP may build a display address:

```text
"{hnum} {hadd}"
```

but it should preserve the two source fields separately.

### Historical and original fields

Observed:

```text
hblock
hlot
oblock
olot
```

Do not use these as current parcel identity without understanding their definitions.

---

## 8. Geometry Notes

Observed centroid-like point:

```json
{
  "lon": -74.0718640939,
  "lat": 40.7121497458
}
```

Observed polygon coordinate order:

```text
[longitude, latitude]
```

### MVP spatial use

Preferred:

```text
parcel geometry
        ↓
polygon intersection
        ↓
zoning / redevelopment / overlay candidates
```

Avoid relying only on `geo_point_2d` when:

- parcel is irregular;
- parcel is large;
- parcel is near a zone boundary;
- parcel intersects multiple regulatory polygons.

---

## 9. Current Schema Risks

### 9.1 One-record sampling risk

This schema is preliminary because only one API record was sampled.

### 9.2 Dataset freshness risk

The parcel source inventory records an older dataset update date. Therefore parcel identity should still be cross-checked.

### 9.3 Geometry-type risk

The sample contains an inner `Polygon`, but the full dataset may include other geometry types or invalid shapes.

### 9.4 Ambiguous field semantics

Fields such as:

```text
macres
cacres
mcode
pcode
rvalue
linkingid
```

require further metadata inspection before being used in agent logic.

### 9.5 Address completeness

The sample has `hnum` and `hadd`, but additional sampling is required to determine:

- null frequency;
- address range behavior;
- abbreviation consistency;
- duplicate-address behavior.

---

## 10. Next Validation Tests

Before production development, test at least:

1. a normal single-family parcel;
2. a condo-qualified parcel;
3. a lot with decimal lot number;
4. an address range;
5. a multiple-parcel development site;
6. a parcel near a zoning boundary;
7. a parcel with non-null `datasource` and `sourcedate`;
8. a parcel that differs from a newer parcel source.

---

## 11. MVP Field Priority

### Tier 1 — Required

```text
block
lot
qual
geo_shape
geo_point_2d
hnum
hadd
x_uid
pams_pin
uniqueid
```

### Tier 2 — Supporting

```text
mun
ssn
mapshtno
imagefile
shape_area
shape_leng
cacres
linkingid
```

### Tier 3 — Investigate before use

```text
macres
pcode
mcode
hblock
hlot
oblock
olot
datasource
sourcedate
status
rvalue
wo
```

### Tier 4 — Not needed for zoning MVP unless a later use case requires them

```text
exempt1
exempt2
other1
other2
other3
```

---

## 12. Preliminary Schema Conclusion

The parcel API is suitable for Phase 2 and likely useful for MVP programmatic support because it provides:

- block;
- lot;
- qualifier;
- address components;
- representative point;
- parcel polygon geometry;
- multiple parcel identifiers;
- tax map sheet linkage.

However, the schema alone does not establish that the dataset is current enough to be the sole parcel source of truth.

Recommended role:

```text
Programmatic parcel candidate source
        +
Current-source cross-check
        ↓
Validated parcel identity
```
