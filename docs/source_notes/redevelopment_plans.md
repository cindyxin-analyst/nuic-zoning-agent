# Redevelopment Plans

**Source ID:** SRC-05  
**Source:** Jersey City Redevelopment Plans  
**Authority:** City of Jersey City – Division of City Planning / Open Data  
**Access:** Public  
**Format:** Plan-specific PDFs and Open Data entries  
**MVP:** Yes  
**Reliability:** High  
**Role:** Primary regulatory source when a parcel falls within an applicable Redevelopment Plan  
**Currency:** Plan-specific; latest plan text and amendment history must be checked per property  
**Last verified:** 2026-07-07

---

## 1. Purpose

Redevelopment Plans define plan-specific regulations for properties within their boundaries.

Depending on the plan, relevant content may include:

- plan boundary;
- plan districts or subdistricts;
- permitted uses;
- conditional or prohibited uses;
- density;
- FAR;
- stories;
- building height;
- lot coverage;
- setbacks;
- parking and loading;
- affordable-housing requirements;
- open-space requirements;
- design standards;
- signage;
- phasing;
- acquisition or disposition provisions;
- administrative provisions;
- amendment history.

For a parcel inside an applicable Redevelopment Plan, the plan document is a primary regulatory source for the feasibility analysis.

---

## 2. Official Access Points

### Jersey City Open Data redevelopment search

```text
https://data.jerseycitynj.gov/explore/?q=redevelopment&disjunctive.features=&disjunctive.theme=&disjunctive.publisher=&disjunctive.modified=&disjunctive.keyword=&disjunctive.language=&sort=title&search=Redevelopment+Plans
```

### City Planning page

```text
https://www.jerseycitynj.gov/cityhall/housinganddevelopment/cityplanning
```

The City Planning resource list links users to Redevelopment Plans, the Official Zoning Map, the Interactive Zoning Map, and Chapter 345.

---

## 3. Core Principle

Never assume:

```text
one PDF found
        =
complete current regulatory history
```

A Redevelopment Plan may have:

- original adoption;
- one or more amendments;
- a consolidated current PDF;
- separate amendment documents;
- changed subdistrict boundaries;
- later ordinance references.

Every plan must therefore have a version-resolution step.

---

## 4. Plan Resolution Workflow

For every property identified as potentially inside a Redevelopment Plan:

### Step 1 — Confirm plan applicability

Record:

```text
plan_name:
map_source:
boundary_status:
near_plan_boundary:
```

Values for `boundary_status`:

```text
INSIDE
OUTSIDE
TOUCHES_BOUNDARY
UNCERTAIN
```

### Step 2 — Identify plan district or subdistrict

Record:

```text
plan_district:
plan_subdistrict:
district_map_page:
district_map_notes:
```

The plan name alone is not enough if standards differ by internal district.

### Step 3 — Find the official plan entry

Record:

```text
dataset_title:
dataset_identifier:
dataset_url:
publisher:
metadata_modified_date:
```

### Step 4 — Build the document chain

Record:

```text
original_adoption_date:
latest_consolidated_plan_date:
amendment_dates:
ordinance_numbers:
```

### Step 5 — Determine the controlling research set

Create a plan manifest:

```yaml
plan_name: Example Redevelopment Plan
property_case: CASE-B
documents:
  - type: consolidated_plan
    date: YYYY-MM-DD
    path: ...
  - type: amendment
    date: YYYY-MM-DD
    ordinance: ...
    path: ...
resolution_status: VERIFIED / PARTIAL / CONFLICT
```

### Step 6 — Extract development standards

Only after the correct plan district and document chain are resolved.

---

## 5. Metadata Date vs. Legal Date

Do not treat an Open Data page's metadata modification timestamp as the legal effective date of the plan.

Keep separate fields:

```text
portal_metadata_modified_date
document_publication_date
plan_adoption_date
amendment_effective_date
ordinance_adoption_date
```

These dates serve different purposes.

For example, a dataset page may be updated after the plan document was adopted. Conversely, an older dataset page may still contain a plan that has later amendments elsewhere.

---

## 6. Document Extraction Schema

For every applicable plan, extract the following structured record.

```yaml
plan_name:
district:
source_document:
source_version:
source_pages:

uses:
  permitted:
  conditional:
  prohibited:
  accessory:

bulk:
  min_lot_area:
  min_lot_width:
  min_lot_depth:
  max_density:
  max_far:
  max_stories:
  max_height:
  max_lot_coverage:
  max_building_coverage:
  front_setback:
  side_setback:
  rear_setback:

parking:
  residential_ratio:
  commercial_ratio:
  bicycle_parking:
  loading:
  reductions_or_exemptions:

affordable_housing:
  requirement:
  percentage:
  applicability:
  notes:

design:
  facade:
  stepbacks:
  ground_floor:
  open_space:
  sustainability:
  other:

exceptions:
  text:
  trigger:
  notes:
```

Every extracted value must include:

```text
document_id
page_number
section_heading
section_number
extraction_date
review_status
```

---

## 7. Document Reading Order

Recommended order:

1. Title / adoption information.
2. Amendment history.
3. Boundary description and map.
4. District / subdistrict map.
5. Definitions.
6. Permitted uses.
7. Bulk standards.
8. Height and stories.
9. Setbacks and stepbacks.
10. Coverage and open space.
11. Parking and loading.
12. Affordable-housing provisions.
13. Design standards.
14. Administrative provisions.
15. Exceptions, waivers, deviations, or special conditions.

Do not search only for the words `height` or `parking`; standards can appear in tables, district-specific subsections, footnotes, and amendment text.

---

## 8. Jackson Hill Validation Case

Jackson Hill is a strong Phase 2 validation case because the workflow should test more than "find a PDF."

The case should verify:

```text
Address
  ↓
Parcel
  ↓
Redevelopment Plan identification
  ↓
Jackson Hill plan confirmation
  ↓
Plan district confirmation
  ↓
Current document / amendment chain
  ↓
Permitted-use section
  ↓
Stories / height
  ↓
Coverage
  ↓
Parking
```

The Jackson Hill Open Data entry should be logged as a plan source, but portal metadata changes must not be confused with legal plan amendment dates.

---

## 9. Cross-Check Procedure

For each redevelopment case:

| Question | Interactive Map | Plan Page | Plan PDF | Amendments / Ordinances | Resolved |
|---|---|---|---|---|---|
| Plan applies? | | | | | |
| District applies? | | | | | |
| Permitted use | N/A | N/A | | | |
| Stories | N/A | N/A | | | |
| Height | N/A | N/A | | | |
| Coverage | N/A | N/A | | | |
| Parking | N/A | N/A | | | |

---

## 10. Amendment Resolution Rules

### Rule 1 — Prefer a clearly labeled consolidated current plan when available

Still record the amendment history.

### Rule 2 — When no consolidated plan is available

Use:

```text
base plan
+
applicable amendments
```

and create a merged research interpretation with explicit provenance.

### Rule 3 — Do not apply an amendment merely because its title mentions the plan

Check:

- amendment scope;
- affected district;
- affected section;
- effective/adoption date;
- whether it applies to the subject parcel.

### Rule 4 — Conflicting documents trigger manual review

Set:

```text
document_resolution_status: CONFLICT
confidence: low
```

---

## 11. Agent Behavior

The Agent should route a redevelopment case differently from a base-zoning case.

```text
parcel
  ↓
redevelopment plan detected?
  ├── no  → Chapter 345 workflow
  └── yes → plan resolution workflow
               ↓
           district resolution
               ↓
           document version resolution
               ↓
           regulatory extraction
```

Recommended internal state:

```json
{
  "redevelopment_plan": "...",
  "plan_district": "...",
  "document_resolution_status": "verified",
  "documents_used": [],
  "amendments_checked": [],
  "confidence": "high"
}
```

---

## 12. Evidence Folder Structure

Recommended:

```text
validation/
  case_B_jackson_hill/
    evidence/
      map_plan_layer.png
      map_plan_district.png
    documents/
      plan_manifest.yaml
      plan_current.pdf
      amendment_YYYY.pdf
    extraction/
      standards.json
      citations.csv
    notes/
      document_resolution.md
      conflicts.md
```

---

## 13. Evidence Log Schema

```text
case_id
address
block
lot
plan_name
plan_district
boundary_status
dataset_identifier
dataset_url
metadata_modified_date
document_title
document_date
adoption_date
amendment_date
ordinance_number
page_number
section_number
section_heading
rule_category
extracted_value
unit
exception
cross_check_status
confidence
analyst
review_status
```

---

## 14. Failure Modes

### Failure 1 — Map shows plan, search does not find it immediately

Preserve the map result and search by:

- exact plan name;
- historic/former plan name;
- address;
- district name;
- related ordinance or amendment name.

### Failure 2 — Multiple plan documents exist

Build a document manifest before extracting standards.

### Failure 3 — District within plan is unclear

Do not apply plan-wide standards to the parcel until the internal district is resolved.

### Failure 4 — Tables conflict with amendment language

Flag the specific rule and escalate to document-resolution review.

### Failure 5 — The parcel is near a plan boundary

Require geometry and map confirmation.

---

## 15. Validation Checklist

- [ ] Plan applicability is confirmed.
- [ ] Plan boundary status is recorded.
- [ ] Plan district/subdistrict is identified.
- [ ] Official plan page is recorded.
- [ ] Dataset identifier is recorded.
- [ ] Current/consolidated plan status is checked.
- [ ] Amendment history is checked.
- [ ] Ordinance numbers are recorded when relevant.
- [ ] Permitted uses are extracted.
- [ ] Stories are extracted.
- [ ] Height is extracted.
- [ ] Coverage is extracted.
- [ ] Setbacks are extracted.
- [ ] Parking is extracted.
- [ ] Affordable-housing requirements are checked.
- [ ] Exceptions and special conditions are checked.
- [ ] Each extracted value has document/page/section provenance.
- [ ] Conflicts are documented rather than hidden.

---

## 16. Open Questions

1. Is there a complete official index of all current plans and amendments?
2. Which plan pages provide consolidated current PDFs?
3. How should the pipeline detect former plan names?
4. Are plan boundary polygons publicly queryable?
5. Are plan subdistrict polygons publicly queryable?
6. How should amendment scope be represented in a structured database?
7. How should superseded text be removed from RAG retrieval?
8. Should PDFs be preprocessed into section-aware chunks or structured rules first?
9. What confidence level requires Zoning Division review?

---

## 17. MVP Decision

**Use in MVP:** Yes.

**Use as:** Primary regulatory source for applicable Redevelopment Plan parcels.

**Reliability:** High after plan applicability, district, and document version are resolved.

**Hard rule:** Do not extract feasibility standards until document resolution is complete.

---

## 18. Official References

```text
https://www.jerseycitynj.gov/cityhall/housinganddevelopment/cityplanning
https://data.jerseycitynj.gov/explore/?q=redevelopment&disjunctive.features=&disjunctive.theme=&disjunctive.publisher=&disjunctive.modified=&disjunctive.keyword=&disjunctive.language=&sort=title&search=Redevelopment+Plans
https://data.jerseycitynj.gov/explore/dataset/jackson-hill-redevelopment-plan-original-adoption0/
https://data.jerseycitynj.gov/explore/dataset/morris-canal-redevelopment-plan/
```
