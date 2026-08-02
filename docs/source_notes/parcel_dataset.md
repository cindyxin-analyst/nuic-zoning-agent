# Parcel Dataset

**Source ID:** SRC-02  
**Source:** Jersey City Parcels Dataset  
**Authority:** City of Jersey City Open Data  
**Access:** Public API / download  
**Format:** JSON, GeoJSON, Shapefile  
**Dataset ID:** `jersey-city-parcels`  
**MVP:** Yes  
**Reliability:** Medium  
**Role:** Programmatic parcel lookup support  
**Published update date:** 2019-05-05  
**Last verified:** 2026-07-07

---

## 1. Purpose

The Parcel Dataset supports the transition from a property location to a parcel identity and parcel geometry.

The intended role is:

```text
Address / location
        ↓
Candidate parcel
        ↓
Block + Lot + qualifier/parcel attributes
        ↓
Parcel geometry
        ↓
Spatial join with zoning and other regulatory polygons
```

This dataset is useful for automation, but its official page states that it was updated on May 5, 2019. It must therefore be treated as a useful programmatic source that requires cross-checking, not as an automatically current source of truth.

---

## 2. Official Access Points

### Dataset page

```text
https://data.jerseycitynj.gov/explore/dataset/jersey-city-parcels/
```

### API page

```text
https://data.jerseycitynj.gov/explore/dataset/jersey-city-parcels/api/
```

### Records endpoint

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/jersey-city-parcels/records
```

Example smoke-test form:

```text
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/jersey-city-parcels/records?limit=1
```

---

## 3. Intended Questions

This source should help answer:

1. What parcel geometry corresponds to the candidate property?
2. What Block is associated with the parcel record?
3. What Lot is associated with the parcel record?
4. Is there a qualifier or other parcel-level identifier?
5. Does one address appear associated with multiple parcels?
6. Does one parcel intersect one or more zoning polygons?
7. Can Block + Lot + qualifier be used as a stable lookup key?

---

## 4. Known Fields Required by the MVP

The inventory currently records the following required parcel information:

```text
block
lot
qualifier / parcel attributes
geo_shape / geometry
```

The complete live API schema must be recorded during the API smoke test.

### Do not assume

Do not assume that the dataset directly supports reliable street-address lookup until the API schema and sample records are inspected.

Address resolution and parcel resolution are separate tasks.

A robust design is:

```text
address
  ↓
geocoder / map lookup
  ↓
candidate point or candidate parcel
  ↓
parcel dataset query / spatial search
  ↓
Block-Lot confirmation
```

---

## 5. API Smoke Test

The first technical test should answer only:

- Is the API reachable?
- What is the response envelope?
- What fields are present?
- What geometry type is returned?
- Are Block and Lot strings, numbers, or mixed values?
- How are qualifiers represented?
- Are null values common?
- Can the API filter by Block and Lot?
- Can the API perform geospatial queries?
- Can results be exported as GeoJSON?

### Save sample output

```text
data/samples/parcel_sample.json
```

### Create a schema note

```text
data/schemas/parcel_schema.md
```

Recommended schema table:

| Field | Type | Nulls Observed | Meaning | MVP Use | Notes |
|---|---|---:|---|---|---|
| block | TBD | TBD | Tax block | Yes | Preserve formatting |
| lot | TBD | TBD | Tax lot | Yes | Preserve formatting |
| qualifier | TBD | TBD | Parcel qualifier | Conditional | Important for condos/splits |
| geometry | TBD | TBD | Parcel polygon | Yes | CRS and topology must be checked |

---

## 6. Recommended Programmatic Workflow

### Option A — Block/Lot lookup

Use when Block and Lot are already known from a current source.

```text
Block + Lot (+ qualifier)
        ↓
Parcel API filter
        ↓
0 / 1 / many records
        ↓
Cross-check geometry and parcel identity
```

### Option B — Spatial lookup

Use when the address has already been geocoded.

```text
Address
  ↓
Geocoded point
  ↓
Point-in-polygon against parcel geometries
  ↓
Candidate parcel
  ↓
Block/Lot confirmation
```

### Option C — Multiple-parcel property

Use when one development site includes multiple lots.

```text
Address / project site
  ↓
Multiple parcel records
  ↓
Parcel set
  ↓
Union for site-level geometry
  ↓
Preserve original Block/Lot list
```

Do not discard individual parcel identities after building a site-level union.

---

## 7. Freshness Risk

### Known issue

```text
Dataset update date: 2019-05-05
```

This creates several possible risks:

- lot mergers or subdivisions after the update;
- changed qualifiers;
- changed assessment records;
- changed address relationships;
- geometry differences from newer parcel sources;
- mismatches with current web-map layers.

### Rule

```text
Old parcel API result
        ≠
automatic current parcel truth
```

When the parcel identity affects feasibility, cross-check with:

- Interactive Zoning Map;
- NJGIN Property Explorer / statewide parcel resources;
- current Jersey City Tax Assessor property search.

---

## 8. Cross-Check Procedure

For each validation case, create this comparison:

| Field | Parcel API | Interactive Map | NJGIN / Current Parcel Source | Tax Assessor | Match |
|---|---|---|---|---|---|
| Address | | | | | |
| Block | | | | | |
| Lot | | | | | |
| Qualifier | | | | | |
| Geometry / location | | | | N/A | |

### Match status values

```text
MATCH
PARTIAL_MATCH
CONFLICT
NOT_AVAILABLE
NOT_CHECKED
```

---

## 9. Conflict Handling

### Different Block/Lot values

Set:

```text
parcel_conflict: true
confidence: low
```

Investigate:

- whether the address spans multiple lots;
- whether a subdivision or merger occurred;
- whether a qualifier is missing;
- whether one source is older.

### Multiple API records

Do not automatically select the first record.

Record all candidates:

```text
candidate_parcels:
  - block:
    lot:
    qualifier:
    geometry_id:
  - block:
    lot:
    qualifier:
    geometry_id:
```

### No API match

Fallback:

```text
Interactive Map / current parcel source
        ↓
manual parcel confirmation
        ↓
record parcel API as stale/unmatched
```

Do not fabricate a parcel match.

---

## 10. Geometry Handling

For MVP spatial work:

1. inspect the source CRS;
2. reproject layers to a common CRS before geometric operations;
3. validate polygon geometry;
4. preserve source geometry;
5. log any repaired geometry separately;
6. avoid relying only on parcel centroid for boundary-sensitive zoning analysis.

Recommended outputs:

```text
raw_geometry
normalized_geometry
geometry_crs
geometry_valid
geometry_repaired
repair_method
```

---

## 11. Agent Behavior

The parcel API should produce a **candidate parcel identity**, not an unquestioned final identity.

Recommended internal result:

```json
{
  "parcel_status": "candidate",
  "block": "...",
  "lot": "...",
  "qualifier": "...",
  "source": "jersey-city-parcels",
  "source_update_date": "2019-05-05",
  "cross_check_required": true,
  "confidence": "medium"
}
```

After successful cross-check:

```json
{
  "parcel_status": "validated",
  "confidence": "high"
}
```

---

## 12. Evidence Log Schema

```text
case_id
input_address
date_checked
dataset_id
source_update_date
api_query
record_count
block
lot
qualifier
geometry_type
geometry_crs
cross_check_sources
cross_check_status
conflict_flag
conflict_notes
sample_json_path
analyst
review_status
```

---

## 13. Validation Checklist

- [ ] API is reachable.
- [ ] Sample JSON is saved.
- [ ] Complete field list is documented.
- [ ] Block type and formatting are documented.
- [ ] Lot type and formatting are documented.
- [ ] Qualifier behavior is documented.
- [ ] Geometry type is documented.
- [ ] CRS is documented.
- [ ] Block/Lot filtering is tested.
- [ ] Spatial querying is tested.
- [ ] Multiple-record behavior is tested.
- [ ] Case A is cross-checked.
- [ ] Case B is cross-checked.
- [ ] Case C tests multiple-parcel or conflict behavior.
- [ ] Stale-data risk is preserved in output metadata.

---

## 14. Open Questions

1. Is a normalized street address field available?
2. What is the exact qualifier field name?
3. Can Block + Lot uniquely identify all parcels?
4. How are condominium units represented?
5. Are geometry polygons valid and topologically consistent?
6. Which CRS is used in each download/API representation?
7. Can the API support geospatial filtering directly?
8. How often do API records disagree with NJGIN or the Tax Assessor?
9. Is the current Interactive Zoning Map using a newer parcel layer?

---

## 15. MVP Decision

**Use in MVP:** Yes.

**Use as:** Programmatic parcel lookup support.

**Reliability rule:** Medium until cross-checked.

**Hard rule:** The existence of an API does not make the dataset the current source of truth.

---

## 16. Official References

```text
https://data.jerseycitynj.gov/explore/dataset/jersey-city-parcels/
https://data.jerseycitynj.gov/explore/dataset/jersey-city-parcels/api/
https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/jersey-city-parcels/records
```
