# Zoning Dataset

**Source ID:** SRC-03  
**Source:** Jersey City Zoning Map Dataset API  
**Authority:** City of Jersey City Open Data  
**Access:** Public API / download  
**Format:** JSON, GeoJSON, GIS polygon dataset  
**Dataset ID:** `zoning-map-20181`  
**MVP:** Yes  
**Reliability:** Medium  
**Role:** Programmatic candidate zoning lookup  
**Currency note:** Dataset is labeled as current (2018) zoning  
**Last verified:** 2026-07-07

---

## 1. Purpose

The zoning polygon dataset supports programmatic identification of a **candidate zoning district** through spatial analysis.

Its intended role is:

```text
Parcel geometry
      +
Zoning polygon geometry
      ↓
Spatial relationship
      ↓
Candidate zoning district
      ↓
Cross-check with current official map sources
      ↓
Applicable regulatory text
```

This dataset should not be used as the only current zoning source because it is labeled as 2018 zoning, while the separate Official Zoning Map source in the inventory states a later map version date of 2025-11-19.

---

## 2. Official Access Points

### API page

```text
https://data.jerseycitynj.gov/explore/dataset/zoning-map-20181/api/
```

### Records endpoint

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/zoning-map-20181/records
```

Example smoke-test form:

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/zoning-map-20181/records?limit=1
```

### Official Zoning Map cross-check source

```text
https://data.jerseycitynj.gov/explore/dataset/zoning-map-2019/images/
```

Inventory currency note:

```text
Latest Official Zoning Map version stated as 2025-11-19
```

---

## 3. Intended Questions

The zoning dataset should help answer:

1. Which zoning polygon contains a point?
2. Which zoning polygon(s) intersect a parcel?
3. Does a parcel intersect more than one zoning district?
4. Is a parcel close to a zoning boundary?
5. Does the API zoning candidate match the current Interactive Zoning Map?
6. Does it match the latest Official Zoning Map?

---

## 4. What This Dataset Does Not Determine

Do not use the polygon dataset alone to determine:

- permitted uses;
- conditional uses;
- stories;
- building height;
- FAR;
- density;
- lot coverage;
- setbacks;
- parking requirements;
- affordable-housing requirements;
- design standards;
- Redevelopment Plan regulations;
- legal nonconforming status.

The zoning polygon identifies a candidate geographic classification. Development standards must come from the applicable regulatory text.

---

## 5. API Smoke Test

The first technical test should document:

- API reachability;
- response structure;
- total record count;
- exact zone-field name;
- other classification fields;
- geometry-field name;
- geometry type;
- CRS;
- null behavior;
- duplicate zone labels;
- geospatial query capability;
- GeoJSON export behavior.

Save:

```text
data/samples/zoning_sample.json
```

Document:

```text
data/schemas/zoning_schema.md
```

Recommended table:

| Field | Type | Meaning | MVP Use | Notes |
|---|---|---|---|---|
| zone field | TBD | Zoning district label | Yes | Confirm exact API name |
| geometry | TBD | Zoning polygon / multipolygon | Yes | Confirm type and CRS |
| other fields | TBD | Supporting attributes | Conditional | Inspect sample and schema |

---

## 6. Spatial Analysis Strategy

### Preferred method — Parcel polygon intersection

For a validated parcel geometry:

```text
parcel_polygon
INTERSECT
zoning_polygons
```

Return:

```text
zone_code
intersection_area
parcel_area
intersection_share
touches_boundary
```

### Why not rely only on parcel centroid?

A centroid-based lookup can hide:

- split-zoned parcels;
- narrow boundary intersections;
- irregular parcels;
- multi-parcel development sites.

For the MVP, use centroid lookup only as a quick candidate method. Parcel-polygon intersection should be preferred for final automated classification.

---

## 7. Recommended Classification Logic

### Case 1 — One clear polygon

```text
one zone
intersection_share approximately 100%
map cross-check matches
        ↓
candidate confidence: high
```

### Case 2 — Multiple polygons

```text
multiple zones
        ↓
calculate area shares
        ↓
flag split zoning
        ↓
manual GIS review
```

### Case 3 — API and current map disagree

```text
API zone != Interactive Map / Official Map
        ↓
source_conflict = true
        ↓
confidence = low
        ↓
investigate map amendment/version
```

Do not silently prefer the API.

---

## 8. Freshness and Version Risk

### Known version issue

```text
API dataset label: current (2018) zoning
Official Zoning Map inventory date: 2025-11-19
```

Potential consequence:

- later rezonings may not be represented;
- map amendments may be missing;
- overlays may be absent;
- Redevelopment Plan boundaries may require separate sources.

### Rule

The API should generate a **programmatic candidate**, then the result must be checked against newer/current official map sources.

---

## 9. Cross-Check Procedure

For each case:

| Field | Zoning API | Interactive Zoning Map | Official Zoning Map | Match |
|---|---|---|---|---|
| Zone | | | | |
| Boundary concern | | | | |
| Redevelopment Plan | N/A or separate | | separate review | |
| Overlay | N/A or separate | | separate review | |

### Match statuses

```text
MATCH
POSSIBLE_MATCH
CONFLICT
BOUNDARY_REVIEW
NOT_AVAILABLE
```

---

## 10. Relationship to Redevelopment Plans

The zoning dataset must not be assumed to encode all Redevelopment Plan applicability.

The workflow should remain:

```text
candidate base zoning
        +
Redevelopment Plan check
        +
Historic / Overlay check
        ↓
regulatory routing decision
```

Routing example:

```text
if redevelopment_plan_applies:
    use redevelopment plan document workflow
else:
    use Chapter 345 base zoning workflow
```

This routing may require nuance because some citywide provisions can still apply depending on the plan text. The agent should preserve the regulatory basis for every extracted standard.

---

## 11. Agent Behavior

Recommended internal result:

```json
{
  "candidate_zone": "...",
  "source": "zoning-map-20181",
  "dataset_currency": "2018-labeled",
  "cross_check_required": true,
  "conflict_flag": false,
  "boundary_flag": false,
  "confidence": "medium"
}
```

After successful comparison:

```json
{
  "validated_zone": "...",
  "validated_against": [
    "Interactive Zoning Map",
    "Official Zoning Map"
  ],
  "confidence": "high"
}
```

---

## 12. Evidence Log Schema

```text
case_id
parcel_id
block
lot
dataset_id
date_checked
api_query
candidate_zone
geometry_type
parcel_area
intersection_area
intersection_share
multiple_zone_count
boundary_flag
interactive_map_zone
official_map_zone
match_status
conflict_notes
analyst
review_status
```

---

## 13. Validation Checklist

- [ ] API is reachable.
- [ ] Sample JSON is saved.
- [ ] Exact zone field is documented.
- [ ] Geometry field is documented.
- [ ] Geometry type is documented.
- [ ] CRS is documented.
- [ ] Point lookup is tested.
- [ ] Parcel-polygon intersection is tested.
- [ ] Split-zone handling is tested.
- [ ] API result is compared with Interactive Map.
- [ ] API result is compared with Official Zoning Map.
- [ ] Case C deliberately tests a boundary or conflict condition.
- [ ] Regulatory routing is tested after zone validation.

---

## 14. Open Questions

1. What is the exact zone-field name?
2. Is geometry Polygon or MultiPolygon?
3. Does the API service expose spatial filtering?
4. Are topology errors present?
5. Does the dataset include every district visible in the current map?
6. Are overlay zones in this dataset or separate layers?
7. Are Redevelopment Plan areas represented separately?
8. Does the current Interactive Zoning Map use a newer zoning feature service?
9. How frequently do API and current map results disagree?
10. What confidence threshold should trigger manual GIS review?

---

## 15. MVP Decision

**Use in MVP:** Yes.

**Use as:** Programmatic candidate zoning lookup.

**Reliability rule:** Medium until validated against current map sources.

**Hard rule:** A successful polygon lookup is not enough to produce a regulatory feasibility conclusion.

---

## 16. Official References

```text
https://data.jerseycitynj.gov/explore/dataset/zoning-map-20181/api/
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/zoning-map-20181/records
https://data.jerseycitynj.gov/explore/dataset/zoning-map-2019/images/
https://experience.arcgis.com/experience/63717e4171904651a65fe9827fcb5571/
```
