# Interactive Zoning Map

**Source ID:** SRC-01  
**Source:** Jersey City Interactive Zoning Map  
**Authority:** City of Jersey City – Division of City Planning  
**Access:** Public web GIS  
**Format:** ArcGIS Experience / interactive web map  
**MVP:** Yes  
**Reliability:** High for discovery and current visual cross-check  
**Role:** Address-based zoning discovery and multi-layer cross-check  
**Last verified:** 2026-07-07

---

## 1. Purpose

The Jersey City Interactive Zoning Map is the primary visual discovery tool for the zoning feasibility workflow.

The source is used to:

search for a property by address;
locate the property on the city map;
identify the apparent zoning district;
identify whether the property is located in a Redevelopment Plan area;
identify Historic District conditions;
identify Overlay Zone conditions;
understand the geographic relationship between the subject property and nearby zoning boundaries.

The map is not treated as the sole regulatory source.

Its primary role in the MVP is:

Address
    ↓
Property location
    ↓
Initial zoning context
    ↓
Redevelopment / historic / overlay screening
    ↓
Cross-check with programmatic and regulatory sources

---

## 2. Official Access Points

### Interactive map

```text
https://experience.arcgis.com/experience/63717e4171904651a65fe9827fcb5571/
```

### City Planning page

```text
https://www.jerseycitynj.gov/cityhall/housinganddevelopment/cityplanning
```

### Zoning Division page

```text
https://www.jerseycitynj.gov/cityhall/housinganddevelopment/zoning
```

The current application is described as displaying Jersey City's:

- Zoning Districts;
- Redevelopment Plans;
- Historic Districts;
- Overlay Zones.

---

## 3. Questions This Source Can Answer

The map should be used to answer the following preliminary questions:

1. Does the entered address resolve to the expected location?
2. Which parcel or group of parcels appears associated with the address?
3. What zoning district is displayed?
4. Is a Redevelopment Plan displayed for the location?
5. Is the property inside or near a Historic District?
6. Is an Overlay Zone displayed?
7. Is the parcel close to a zoning or plan boundary?
8. Are there multiple regulatory layers that require additional review?

---

## 4. Questions This Source Cannot Answer Alone

Do not use the Interactive Zoning Map alone to conclude:

- the final permitted-use determination;
- exact height, stories, density, FAR, lot coverage, setbacks, or parking requirements;
- which version of a Redevelopment Plan is legally operative;
- whether a recent ordinance has amended a relevant regulation;
- whether a particular proposed use fits a defined use category;
- whether a property has legal nonconforming rights;
- whether a variance, prior approval, or special condition applies;
- whether a parcel boundary shown in another dataset is current.

Those questions require regulatory-text review and, when ambiguity remains, human review or formal municipal interpretation.

---

## 5. Manual Research Workflow

For every validation case, follow this sequence.

### Step 1 — Enter the address

Record:

```text
input_address:
normalized_address:
search_result_label:
search_result_count:
```

Check that the selected result is physically located where expected.

### Step 2 — Confirm the selected location

Record:

```text
map_center:
selected_feature_type:
parcel_selected:
selection_method:
```

Do not assume that the geocoder result and parcel selection are the same object.

### Step 3 — Record parcel context shown by the map

Capture any available:

```text
block:
lot:
qualifier:
parcel_id:
```

If the map does not expose these fields, mark them as unavailable rather than inferring them.

### Step 4 — Record all regulatory layers

Record separately:

```text
base_zoning_district:
redevelopment_plan:
redevelopment_plan_district:
historic_district:
overlay_zone:
other_special_layer:
```

Never collapse multiple regulatory layers into a single generic `zone` field.

### Step 5 — Check boundary conditions

Record:

```text
near_zone_boundary: true/false
near_plan_boundary: true/false
near_overlay_boundary: true/false
boundary_uncertainty_notes:
```

Boundary cases should automatically receive lower confidence and manual GIS review.

### Step 6 — Save evidence

For each case, save:

```text
evidence/
  map_address_search.png
  map_selected_parcel.png
  map_zoning_layer.png
  map_redevelopment_layer.png
  map_overlay_or_historic_layer.png
```

Not every case needs all five screenshots, but the evidence folder should make the result reproducible.

---

## 6. Technical Investigation

The web application is an ArcGIS Experience. For the MVP, the map should first be treated as a manual validation and cross-check source.

The underlying ArcGIS service architecture must still be documented.

### Investigation tasks

- identify the Experience item metadata;
- identify the web map item(s) used by the Experience;
- identify feature service URLs;
- identify layer IDs;
- identify layer names;
- identify update timestamps;
- identify query capabilities;
- identify whether parcel, zoning, redevelopment, historic, and overlay layers are separate services;
- determine whether the current web-map layers are newer than the downloadable Open Data datasets.

### Required output

Create a future technical record such as:

```text
arcgis_item_inventory.csv
```

Recommended columns:

```text
experience_item_id
webmap_item_id
service_name
service_url
layer_id
layer_name
geometry_type
last_edit_date
supports_query
supports_geojson
notes
```

Until this is completed, the field in the inventory remains:

```text
Underlying ArcGIS service to be identified
```

---

## 7. Freshness and Version Control

The map is a live web application, but "live" does not automatically mean that every underlying layer is current.

For every Phase 2 validation run, record:

```text
date_checked:
map_url:
app_item_id:
visible_layer_name:
visible_result:
comparison_source:
comparison_result:
match_status:
```

### Rule

A current-looking UI must not override a clear conflict with:

- the latest Official Zoning Map;
- a current ordinance;
- an applicable Redevelopment Plan and its amendments;
- a formal municipal determination.

A conflict should trigger investigation, not silent source substitution.

---

## 8. Cross-Check Rules

### Zoning district

```text
Interactive Zoning Map
        +
Official Zoning Map
        +
Zoning Dataset API candidate
        ↓
Match / conflict assessment
```

### Parcel identity

```text
Interactive Zoning Map
        +
NJGIN / current parcel source
        +
Tax Assessor property search
        +
Jersey City parcel API
        ↓
Address ↔ Block ↔ Lot ↔ Geometry confirmation
```

### Redevelopment applicability

```text
Interactive Zoning Map
        +
Official plan boundary context
        +
Plan-specific page and PDF
        ↓
Plan name + internal district + version chain
```

---

## 9. Failure Modes

### Failure 1 — Address returns multiple results

Agent behavior:

```text
status: ambiguous_address
confidence: low
action: preserve all candidates and require disambiguation/manual review
```

### Failure 2 — Address point is not clearly inside the expected parcel

Do not use the geocoder point alone as parcel identity.

### Failure 3 — Parcel appears to touch multiple zoning polygons

Require parcel-polygon spatial analysis and manual map review.

### Failure 4 — Map shows Redevelopment Plan but the Open Data search is unclear

Preserve the map result as a candidate and research the plan name, plan page, plan PDF, and amendment history.

### Failure 5 — Map and Official Zoning Map disagree

Set:

```text
source_conflict: true
confidence: low
```

Do not produce a definitive zoning conclusion until reviewed.

---

## 10. Agent Behavior

For the MVP, the map should support the following logic:

```text
Address
  ↓
Map discovery
  ↓
Candidate parcel and regulatory layers
  ↓
Cross-check with structured datasets and official map
  ↓
Retrieve applicable regulatory text
  ↓
Extract standards
  ↓
Return evidence-backed preliminary feasibility summary
```

The map should never be the only source behind a statement such as:

```text
"This property can build X stories."
```

That statement must be supported by applicable regulatory text.

---

## 11. Evidence Log Schema

Recommended fields:

```text
case_id
input_address
normalized_address
date_checked
map_url
search_result_label
block
lot
base_zoning_district
redevelopment_plan
redevelopment_plan_district
historic_district
overlay_zone
near_boundary
map_screenshot_paths
cross_check_sources
conflict_flag
conflict_notes
analyst
review_status
```

---

## 12. Validation Checklist

- [ ] Address search returns expected location.
- [ ] Selected location is confirmed.
- [ ] Parcel context is recorded.
- [ ] Base zoning is recorded separately.
- [ ] Redevelopment Plan is checked.
- [ ] Plan subdistrict is checked when relevant.
- [ ] Historic District is checked.
- [ ] Overlay Zone is checked.
- [ ] Boundary uncertainty is recorded.
- [ ] Screenshots are saved.
- [ ] Result is cross-checked against another official source.
- [ ] Regulatory text is identified before feasibility conclusions are made.

---

## 13. Open Questions

1. Which ArcGIS feature services power the current Experience?
2. What are their last-edit timestamps?
3. Is the zoning layer newer than `zoning-map-20181`?
4. Is the parcel layer newer than `jersey-city-parcels`?
5. Can the underlying layers be queried directly without UI automation?
6. Are redevelopment-plan subdistricts represented as structured polygons?
7. Are Historic District and Overlay Zone layers queryable through public services?
8. How should the pipeline handle a parcel intersecting multiple regulatory polygons?

---

## 14. MVP Decision

**Use in MVP:** Yes.

**Use as:** Discovery source and high-value visual cross-check.

**Do not use as:** Sole legal or regulatory source.

**Default confidence rule:**  
A map result can generate a candidate classification. Final feasibility fields must be supported by the applicable regulatory text and cross-source validation.

---

## 15. Official References

```text
https://experience.arcgis.com/experience/63717e4171904651a65fe9827fcb5571/
https://www.jerseycitynj.gov/cityhall/housinganddevelopment/cityplanning
https://www.jerseycitynj.gov/cityhall/housinganddevelopment/zoning
```
