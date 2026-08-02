# Regulatory Text

**Source ID:** SRC-06  
**Source:** Current Chapter 345 / Jersey City Land Development Ordinance  
**Authority:** City of Jersey City / Municipal Code publisher  
**Access:** Public web code  
**Format:** HTML / ordinance text  
**Identifier:** Chapter 345 – Zoning  
**MVP:** Yes  
**Reliability:** High  
**Role:** Primary regulatory source for base zoning and citywide zoning standards  
**Currency:** Current online code; effective date and recent amendments must be verified at time of analysis  
**Last verified:** 2026-07-07

---

## 1. Purpose

Chapter 345 is the core regulatory text for Jersey City zoning research outside, and in some cases alongside, plan-specific regulations.

The source may contain:

- definitions;
- use regulations;
- permitted and conditional uses;
- dimensional and bulk standards;
- residential design standards;
- parking and loading requirements;
- signage standards;
- procedures and applications;
- development review requirements;
- other citywide zoning provisions.

The Agent should use regulatory text to support actual feasibility statements.

---

## 2. Official Access Points

### Current online Code of Ordinances

```text
https://library.municode.com/nj/jersey_city/codes/code_of_ordinances
```

### City Planning resources

```text
https://www.jerseycitynj.gov/cityhall/housinganddevelopment/cityplanning
```

### Zoning Division

```text
https://www.jerseycitynj.gov/cityhall/housinganddevelopment/zoning
```

### Past zoning ordinances reference page

```text
https://data.jerseycitynj.gov/explore/dataset/past-zoning-ordinances/
```

The past-ordinances source is for reference. Current analysis should use the current Land Development Ordinance, the Official Zoning Map, and applicable Redevelopment Plans.

---

## 3. Regulatory Routing Logic

The Agent should first determine which regulatory path applies.

```text
validated parcel
        ↓
validated zoning / plan status
        ↓
redevelopment plan applies?
        ├── NO  → Chapter 345 base-zone workflow
        └── YES → Redevelopment Plan workflow
                    +
                  check citywide provisions that remain applicable
```

Do not assume that entering a Redevelopment Plan means every Chapter 345 provision is irrelevant. The applicable plan text and citywide provisions must be read together where necessary.

---

## 4. Questions This Source Should Answer

For a base-zoning parcel, research should determine:

### Use

- Is the proposed use permitted?
- Is it conditional?
- Is it accessory?
- Is a use definition relevant?
- Are there special use conditions?

### Bulk and dimensional standards

- minimum lot area;
- minimum lot width;
- minimum lot depth;
- density;
- FAR;
- maximum stories;
- maximum building height;
- building coverage;
- lot coverage;
- front-yard setback;
- side-yard setback;
- rear-yard setback;
- stepback requirements.

### Parking and circulation

- residential parking ratio;
- commercial parking ratio;
- bicycle parking;
- loading;
- shared parking;
- reductions;
- exemptions;
- location and dimensional requirements.

### Other relevant controls

- signs;
- landscaping;
- open space;
- design standards;
- application procedures;
- review thresholds;
- special district provisions.

---

## 5. Regulatory Extraction Schema

Every extracted standard should use a structured record.

```yaml
jurisdiction: Jersey City
regulatory_source: Chapter 345
zone:
section_number:
section_heading:
subsection:
source_url:
effective_date_checked:
date_retrieved:

rule_category:
rule_name:
value:
unit:
condition:
exception:
applicability:
notes:

citation:
  section:
  paragraph:
  page: null

review:
  extraction_method:
  analyst:
  status:
  confidence:
```

Do not store a number without its applicability condition.

Bad:

```text
height = 40 ft
```

Better:

```text
rule_name: max_building_height
value: 40
unit: ft
condition: applies to [specific district/use/building condition]
source_section: ...
exception: ...
```

---

## 6. Reading Workflow

For each base-zoning case:

### Step 1 — Validate zone first

Do not search regulations before the zone is validated.

### Step 2 — Identify relevant district section

Record:

```text
zone:
article:
section:
section_heading:
```

### Step 3 — Check definitions

A use label in the underwriting question may not match the ordinance's defined term.

Record:

```text
proposed_use_term:
ordinance_defined_term:
definition_section:
classification_uncertainty:
```

### Step 4 — Review permitted-use provisions

Record:

```text
use_status:
PERMITTED / CONDITIONAL / PROHIBITED / UNCERTAIN
```

### Step 5 — Extract dimensional standards

Preserve:

```text
standard
value
unit
condition
exception
section
```

### Step 6 — Check parking and other citywide sections

Do not assume all standards are located in the district section.

### Step 7 — Check recent amendments

If a relevant section has a recent amendment or ordinance notice, verify whether the current online code already incorporates it.

### Step 8 — Cross-check interpretation

When meaning is unclear, do not convert ambiguity into a confident answer.

---

## 7. Current-Code and Amendment Control

The source inventory states:

```text
Current online code; effective date must be verified at time of analysis
```

The code and municipal ordinance pages can reflect recent amendments to Chapter 345.

For every regulatory extraction batch, record:

```text
code_url
date_checked
code_version_or_currency_note
relevant_section
recent_amendment_search_completed
amendment_found
ordinance_number
amendment_date
incorporated_in_current_text
```

### Rule

Do not use a downloaded historical zoning ordinance PDF as current law merely because it is easier to parse.

---

## 8. Relationship to the Official Zoning Map

The regulatory text and zoning map answer different questions.

```text
Map:
Where is the district?

Text:
What does the district allow and require?
```

The Agent needs both.

A zoning district label without regulatory text is incomplete.

Regulatory text without a validated parcel classification may be applied to the wrong property.

---

## 9. Relationship to Redevelopment Plans

For plan parcels:

1. identify the plan;
2. identify the plan district;
3. resolve the current document set;
4. extract plan-specific standards;
5. check whether any citywide Chapter 345 provisions remain applicable;
6. preserve the regulatory basis for every conclusion.

Recommended field:

```text
regulatory_basis:
  - source_type: redevelopment_plan
    document:
    section:
  - source_type: chapter_345
    section:
    reason_applies:
```

---

## 10. Formal Interpretation and Escalation

The Jersey City Zoning Division states that it enforces and interprets the City's Zoning and Land Use Ordinances and Redevelopment Plans.

A Zoning Determination Letter (ZDL) is the formal escalation path for questions involving:

- classification of uses;
- interpretation of ordinances;
- applicability of regulations;
- specific use permission questions;
- legal nonconforming status questions.

The Agent must not present itself as issuing a formal zoning determination.

### Escalation conditions

Set:

```text
needs_human_review: true
```

when:

- the proposed use does not map cleanly to a defined use;
- ordinance text and plan text appear inconsistent;
- recent amendments are not clearly incorporated;
- exceptions depend on facts not available to the Agent;
- legal nonconforming status is relevant;
- map sources conflict;
- applicability requires an official interpretation.

---

## 11. Agent Answer Standard

Every feasibility answer should separate:

### Fact from source

```text
The validated zoning district is ...
```

### Extracted rule

```text
The applicable section states a maximum ...
```

### Calculation

```text
Based on a lot area of ..., the preliminary capacity calculation is ...
```

### Assumption

```text
This assumes ...
```

### Uncertainty

```text
The following issue remains unresolved ...
```

### Escalation

```text
This issue should be confirmed through planner review / formal ZDL if required.
```

---

## 12. Citation Requirements for the Agent

Every regulatory output field should include:

```text
source_title
source_url
section_number
section_heading
subsection
date_checked
```

For PDFs, also include:

```text
page_number
document_version
```

The Agent should not return uncited regulatory values.

---

## 13. Evidence Log Schema

```text
case_id
address
block
lot
validated_zone
redevelopment_plan
regulatory_route
source_title
source_url
date_checked
section_number
section_heading
subsection
rule_category
rule_name
value
unit
condition
exception
recent_amendment_checked
amendment_notes
interpretation_uncertainty
needs_human_review
confidence
analyst
review_status
```

---

## 14. Failure Modes

### Failure 1 — Search result points to a historical ordinance

Reject as current authority unless the task specifically requires historical analysis.

### Failure 2 — Only the district table is extracted

Check citywide sections and cross-references.

### Failure 3 — Numeric value is extracted without conditions

Reject the extraction as incomplete.

### Failure 4 — A use is matched by natural-language similarity only

Require definition review and human escalation when classification remains uncertain.

### Failure 5 — Recent amendment exists but incorporation is unclear

Flag:

```text
amendment_status: unresolved
confidence: low
```

### Failure 6 — Redevelopment Plan parcel is analyzed only under base zoning

Reject the analysis and reroute to plan resolution.

---

## 15. Validation Checklist

- [ ] Zone is validated before text extraction.
- [ ] Regulatory route is documented.
- [ ] Current code source is used.
- [ ] Definitions are checked.
- [ ] Use status is extracted.
- [ ] Stories are checked.
- [ ] Height is checked.
- [ ] FAR/density is checked.
- [ ] Coverage is checked.
- [ ] Setbacks are checked.
- [ ] Parking is checked.
- [ ] Citywide cross-references are reviewed.
- [ ] Recent amendments are checked.
- [ ] Exceptions and conditions are preserved.
- [ ] Every value has section-level provenance.
- [ ] Interpretation uncertainty is recorded.
- [ ] Human review is triggered when required.

---

## 16. Open Questions

1. What is the most reliable machine-readable method for retrieving current Chapter 345 text?
2. Can section-level change history be tracked automatically?
3. How should recent unincorporated amendments be detected?
4. Should regulatory text be stored as HTML sections, normalized Markdown, or structured rules?
5. Which sections are needed for the MVP beyond district-specific tables?
6. How should definitions and cross-references be linked in retrieval?
7. What legal disclaimer language should the MVP output use?
8. What uncertainty threshold should trigger ZDL recommendation?
9. How should plan-specific and citywide rules be merged without double counting or contradiction?

---

## 17. MVP Decision

**Use in MVP:** Yes.

**Use as:** Primary regulatory source for base zoning and applicable citywide standards.

**Reliability:** High when current text, applicability, and amendments are verified.

**Hard rule:** The Agent must separate source facts, extracted regulations, calculations, assumptions, and unresolved interpretation issues.

---

## 18. Official References

```text
https://library.municode.com/nj/jersey_city/codes/code_of_ordinances
https://www.jerseycitynj.gov/cityhall/housinganddevelopment/cityplanning
https://www.jerseycitynj.gov/cityhall/housinganddevelopment/zoning
https://data.jerseycitynj.gov/explore/dataset/past-zoning-ordinances/
```
