# Case A — 285 Liberty Avenue

Status:
Phase 1 Manual Workflow Validation — Complete with Open Items

Case Type:
Base Zoning District

Primary Purpose:
Validate the base-zoning workflow from address resolution through
regulation extraction and partial preliminary envelope analysis.

## 1. Address Resolution

Input Address:
285 Liberty Ave, Jersey City, NJ

Normalized Address:
285 Liberty Avenue, Jersey City, NJ

Search Result:
The address search returned a parcel record for 285 LIBERTY AVENUE.

Map Location Found:
Yes

Multiple Candidate Results:
No

Notes:
The address was successfully resolved to a single parcel record.
The parcel information panel displays Block 3304 and Lot 46.
No address ambiguity was observed during the initial search.

### Question 1: Where do I enter the address?

Answer:
The property address is entered into the address search bar of the Jersey City Interactive Zoning Map.

Observed Action:
Enter "285 Liberty Ave, Jersey City, NJ" into the address search field.

### Question 2: How does the website locate the property?

Observed Workflow:

Address search
→ Map zooms to property location
→ User manually selects the parcel
→ Parcel Information & Statistics panel opens

## 2. Parcel Identification

Address:
285 Liberty Avenue, Jersey City, NJ

Block:
3304

Lot:
46

Additional Lots:
None identified from the initial parcel search.

Parcel Area:
Approximately 3,949 SF, calculated from the displayed lot description of 39.49 ft × 100 ft.

Lot Width:
39.49 ft

Lot Depth:
100 ft

Parcel Geometry:
To be verified from the Tax Map or parcel geometry layer.

Corner Lot:
To be verified.

Irregular Geometry:
To be verified.

Multiple Parcels:
No indication of multiple parcels in the initial search result.

Building Description:
Vacant Land

Owner Name:
285 LIBERTY AVE. JCNJ, LLC

Primary Source:
Jersey City Interactive Zoning Map — Parcel Information & Statistics panel

Cross-check Source:
Pending verification using an independent parcel or tax record source.

Confidence:
Medium

Notes:
The initial source identifies the property as Block 3304, Lot 46.
The displayed lot description is 39.49 × 100 feet.
Parcel identity should be independently cross-checked before increasing confidence to High.

### Question 3: What parcel information appears?

The Parcel Information & Statistics panel displays:

- Parcel Address
- Block
- Lot
- Tax Map Link
- Building Description
- Lot Description
- Owner Name

For this property, the displayed information is:

- Parcel Address: 285 LIBERTY AVENUE
- Block: 3304
- Lot: 46
- Building Description: VACANT LAND
- Lot Description: 39.49 × 100
- Owner Name: 285 LIBERTY AVE. JCNJ, LLC

### Question 4: Where is Block shown?

The Block number is displayed in the "Parcel Information & Statistics"
table in the row labeled "Block."

Finding:
Block 3304

### Question 5: Where is Lot shown?

The Lot number is displayed in the "Parcel Information & Statistics"
table in the row labeled "Lot."

Finding:
Lot 46

### 4. Parcel Cross-check
| Field | Primary Source | Cross-check Source | Match |
|---|---|---|---|
| Address | 285 Liberty Avenue | 285 Liberty Avenue | Yes |
| Block | 3304 | 3304 | Yes |
| Lot | 46 | 46 | Yes |
| Lot Dimensions | 39.49 × 100 ft | [value] | Yes / No |

## 5. Zoning Framework Identification

Base Zoning District:
R-1 Neighborhood Housing District

Redevelopment Plan:
None identified for this case.

Subdistrict / Zone Within Plan:
Not applicable.

Overlay:
Not identified in the current research stage.

Historic Condition:
No historic condition has been identified in the current research stage.

Other Special Condition:
None identified at this stage.

Primary Governing Document:
Jersey City Land Development Ordinance,
§ 345-41, R-1 Neighborhood Housing District

Zoning Framework Type:
Base Zoning District

Reason This Framework Applies:
The property was identified through the zoning map workflow as being located
within the R-1 Neighborhood Housing District. Therefore, the primary
development standards for the property are governed by § 345-41 of the
Jersey City Land Development Ordinance.

Confidence:
High for the base zoning district identification, subject to final parcel
cross-check and confirmation that no additional overlay or special district
applies.

Notes:
This case represents the base-zoning "happy path" for the MVP workflow:

Address
→ Parcel
→ Base Zoning District
→ Land Development Ordinance
→ Applicable Development Standards
→ Preliminary Development Envelope

## 5. Document Resolution

### 5.1 Governing Document

Document Name:
Jersey City Land Development Ordinance,
§ 345-41 — R-1 Neighborhood Housing District

Document Type:
Land Development Ordinance / Base Zoning District Regulation

Applicable District:
R-1 Neighborhood Housing District

Source:
Official zoning ordinance extract provided for the R-1 Neighborhood Housing District.

Relevant Section:
§ 345-41

Document Status Observed:
The supplied document extract was created on April 8, 2026
and identifies Supplement No. 52.

Relevant Amendment Information:
- R-1 district provisions added through Ordinance No. 22-084
- Additional amendment history includes Ordinance No. 23-103
- Accessory use provisions indicate amendment by Ordinance No. 24-011

Primary Sections Relevant to This Case:
- B. Permitted Principal Uses
- C. Permitted Accessory Uses
- D. Prohibited Uses
- E. Density and Bulk Standards
- F. Parking Standards
- G. Permitted Conditional Uses

Does a Redevelopment Plan Apply?
No redevelopment plan has been identified for this case.

Does the Document Replace Another Governing Plan?
Not applicable based on the current base-zoning workflow.

Confidence:
High for the identified R-1 regulatory document.

Notes:
Unlike a redevelopment-plan case, this property follows the direct workflow:

Parcel
→ R-1 District
→ § 345-41
→ Development Standards

## 6. Regulation Extraction

### 6.1 Permitted Principal Uses

The R-1 district permits the following principal uses:

- Residential
- Houses of worship
- Civic uses
- Parks and playgrounds
- Essential services
- Schools
- Governmental uses
- Certain existing first-floor commercial uses subject to historical storefront conditions
- Adult day care
- Assisted living residences
- Nursing homes
- Senior housing
- Public utilities, excluding natural gas transmission lines

Prohibited Use Identified:
- Class 5 Cannabis Retailers

Primary Feasibility Interpretation:
Residential development is a permitted principal use.

Evidence Type:
Source Fact

Confidence:
High

### 6.2 Applicable Lot-Size Category

Parcel Dimensions:
39.49 ft × 100 ft

Calculated Parcel Area:
3,949 SF

Calculation:
39.49 × 100 = 3,949 SF

Applicable Regulatory Category:
Lots 3,200 square feet or more

Reason:
The calculated parcel area of 3,949 SF exceeds the 3,200 SF threshold.

Evidence Type:
Parcel Calculation + Source Rule

Confidence:
High

### 6.3 Applicable Development Standards

| Regulation | Applicable Standard | Evidence Type | Confidence |
|---|---|---|---|
| Minimum Lot Size | 2,500 SF or predominant Blockfront lot area, whichever is less | Source Fact | High |
| Minimum Lot Width | 25 ft | Source Fact | High |
| Minimum Lot Depth | No standard | Source Fact | High |
| Maximum Principal Building Height | 3 stories / 35 ft | Source Fact | High |
| Minimum Rear Yard Setback | 25% of lot depth | Source Fact | High |
| Maximum Lot Coverage | 85% | Source Fact | High |
| Front Yard Setback | Match applicable adjacent building line | Source Fact + Site Context Required | Medium |
| Side Yard Setback | Depends on detached, semi-detached, attached, or zero-lot-line condition | Source Fact + Site Context Required | Medium |
| Parking Requirement | No minimum off-street parking required for lots 50 ft wide or less | Source Fact | High |

### 6.4 Parking Standards

Lot Width:
39.49 ft

Applicable Rule:
For lots with a lot width of 50 feet or less,
off-street parking is not required.

Preliminary Finding:
No minimum off-street parking requirement applies based on lot width.

Important Distinction:
"No parking required" does not necessarily mean that parking is prohibited.

Whether off-street parking may be provided depends on:
- lot type,
- ward,
- lot width,
- Blockfront conditions,
- and other applicable parking standards.

Evidence Type:
Source Fact + Parcel Comparison

Confidence:
High for the conclusion that no minimum parking is required.

## 7. Preliminary Development Envelope Calculation

### 7.1 Calculation Status

The available parcel information and R-1 zoning regulations are sufficient
to calculate part of the preliminary regulatory envelope.

However, the exact site-resolved development envelope cannot yet be
determined because the applicable front-yard and side-yard setback conditions
depend on adjacent building and site-context information that is not currently
available.

Calculation Status:

- Parcel Area: Resolved
- Lot-Size Rule Category: Resolved
- Maximum Height: Resolved
- Maximum Stories: Resolved
- Rear Yard Setback: Resolved
- Maximum Lot Coverage: Resolved
- Minimum Parking Requirement: Resolved
- Front Yard Setback: Unresolved
- Side Yard Setback: Unresolved
- Exact Building Width: Unresolved
- Exact Building Depth: Unresolved
- Exact Building Footprint: Unresolved
- Preliminary GFA Indicator: Unresolved

### 7.2 Parcel Area

Lot Width:
39.49 ft

Lot Depth:
100 ft

Calculation:

39.49 ft × 100 ft
= 3,949 SF

Calculated Parcel Area:
3,949 SF

Evidence Type:
Parcel Data + Deterministic Calculation

Confidence:
High

### 7.3 Applicable Lot-Size Category

Calculated Parcel Area:
3,949 SF

Applicable R-1 Bulk Standard Category:
Lots 3,200 square feet or more

Decision Logic:

3,949 SF ≥ 3,200 SF

Therefore, the parcel falls within the R-1 bulk standard category
for lots of 3,200 square feet or more.

Confidence:
High

### 7.4 Minimum Rear Yard Setback

Applicable Standard:
25% of lot depth

Lot Depth:
100 ft

Calculation:

100 ft × 0.25
= 25 ft

Minimum Rear Yard Setback:
25 ft

Confidence:
High

### 7.5 Height Envelope

Maximum Stories:
3 stories

Maximum Building Height:
35 ft

Maximum Parapet Height:
42 inches above a flat roof or eave

Preliminary Finding:
The vertical regulatory envelope is limited to three stories
and 35 feet for the principal structure.

Confidence:
High

### 7.6 Maximum Lot Coverage

Applicable Maximum Lot Coverage:
85%

Parcel Area:
3,949 SF

Calculation:

3,949 SF × 0.85
= 3,356.65 SF

Maximum Lot Coverage Area:
Approximately 3,357 SF

Important Limitation:
The maximum lot coverage value does not, by itself, establish the
maximum building footprint.

The actual development envelope may be further constrained by:

- required rear yard setback;
- applicable front yard setback;
- applicable side yard setbacks;
- building form;
- adjacent building conditions.

Confidence:
High for the mathematical calculation.
Incomplete for determining the final building footprint.

### 7.7 Potential Side-Yard Rule Branches
#### Branch A — Detached Building

Applicable Rule:
For a detached building:

- minimum setback for one side: 2 ft
- minimum combined setback for both sides: 5 ft 1 in

If this rule branch applies, the preliminary geometric width limit based
only on side-yard setbacks would be:

39.49 ft − 5.083 ft
= approximately 34.41 ft

Important Limitation:
This is not a confirmed buildable width.
The detached-building rule branch has not yet been confirmed for the subject property.

---

#### Branch B — Semi-Detached Building

Applicable Rule:
For a semi-detached building:

- minimum setback on one side: 3 ft 1 in
- other side: no setback

If this rule branch applies:

39.49 ft − 3.083 ft
= approximately 36.41 ft

Important Limitation:
This is not a confirmed buildable width.
The semi-detached rule branch has not yet been confirmed.

---

#### Branch C — Attached / Zero-Lot-Line Building

Potential Width:
Up to the full lot width of 39.49 ft may be geometrically possible
under an applicable attached or zero-lot-line rule branch.

Important Limitation:
This condition depends on adjacent building conditions and cannot be assumed.

Current Conclusion:
The applicable side-yard rule branch remains unresolved pending site-context review.

---

### 7.8 Conditional Envelope Status

| Envelope Component | Status | Reason |
|---|---|---|
| Parcel Area | Resolved | Parcel dimensions available |
| Lot-Size Category | Resolved | Parcel area exceeds 3,200 SF threshold |
| Maximum Stories | Resolved | R-1 standard |
| Maximum Height | Resolved | R-1 standard |
| Rear Yard Setback | Resolved | 25% of 100-ft lot depth |
| Maximum Lot Coverage | Resolved | Applicable lot-size category |
| Front Yard Setback | Unresolved | Depends on adjacent building line |
| Side Yard Rule Branch | Unresolved | Depends on building form and adjacent conditions |
| Exact Buildable Width | Unresolved | Side-yard branch not selected |
| Exact Buildable Depth | Unresolved | Front setback not established |
| Exact Building Footprint | Unresolved | Width and depth remain conditional |
| Preliminary GFA | Unresolved | Reliable footprint is not yet available |

### 7.9 Conditional Coverage Requirement

Applicable Rule:
When building coverage exceeds 65%, a green roof system,
solar panel system, or combination thereof is required onsite
equal to at least 10% of lot area.

65% Building Coverage Threshold:

3,949 SF × 0.65
= 2,566.85 SF

Required Performative Roof Area If Triggered:

3,949 SF × 0.10
= 394.9 SF

Preliminary Interpretation:
If the selected development scenario results in building coverage
above 65%, approximately 395 SF of qualifying green roof,
solar-panel system area, or a combination thereof would be required.

Trigger Status:
Unresolved

Reason:
No final building footprint has yet been selected.

Confidence:
High for rule extraction and calculations.
Conditional for project applicability.

## 9. Preliminary Feasibility Finding

The property at 285 Liberty Avenue is a 3,949 SF parcel analyzed
under the R-1 Neighborhood Housing District framework.

Residential development is a permitted principal use.

For the parcel's applicable lot-size category, the currently resolved
dimensional standards include:

- maximum principal building height of 3 stories and 35 ft;
- minimum rear yard setback of 25 ft, based on 25% of the 100-ft lot depth;
- maximum lot coverage of 85%;
- no minimum off-street parking requirement based on the lot width
  of 39.49 ft.

The available information is sufficient to establish a partial regulatory
development envelope.

However, the exact horizontal development envelope cannot yet be finalized
because:

1. the front-yard setback depends on adjacent building-line conditions; and
2. the applicable side-yard rule branch depends on building form and
   neighboring site conditions.

Therefore, the following remain unresolved:

- exact buildable width;
- exact buildable depth;
- exact building footprint;
- reliable preliminary GFA.

The R-1 rules also contain a conditional coverage requirement.
If building coverage exceeds 65%, the project would trigger a requirement
for qualifying green-roof, solar-panel system area, or a combination thereof
equal to at least 10% of the lot area.

Overall Confidence:
Medium-High

Reason:
The governing zoning framework and several key dimensional standards
are clearly identified. However, the full site-resolved development envelope
requires additional adjacent-building and site-context information.

## 10. Case A Lessons Learned

### Workflow Finding 1

A single property address can be resolved into parcel-level information
including Block, Lot, and lot dimensions.

### Workflow Finding 2

For a base-zoning case, the governing regulation can be identified directly
from the zoning district without requiring redevelopment-plan resolution.

### Workflow Finding 3

Not all zoning standards can be converted directly into a single numerical
development envelope.

Some standards are deterministic from parcel dimensions, including:

- parcel area;
- lot-size category;
- rear-yard calculation;
- maximum height;
- maximum stories;
- maximum lot coverage calculation.

Other standards depend on additional site context, including:

- front-yard setback;
- side-yard setback;
- applicable building-form scenario.

### Workflow Finding 4

The Agent must distinguish among:

1. Known source facts;
2. Deterministic calculations;
3. Conditional rules;
4. Missing required inputs;
5. Unsupported assumptions.

### Workflow Finding 5

When required information is unavailable, the Agent should return a partial
assessment and clearly identify unresolved conditions instead of generating
an unsupported development estimate.

## Case Status Summary

| Workflow Component | Status |
|---|---|
| Address Resolution | Complete |
| Initial Parcel Identification | Complete |
| Parcel Cross-check | Pending / Complete, depending on current verification |
| Zoning Framework Identification | Complete |
| Governing Document Resolution | Complete |
| Regulation Extraction | Complete |
| Lot-Size Rule Branch Selection | Complete |
| Height and Stories | Complete |
| Rear Yard Calculation | Complete |
| Maximum Lot Coverage Calculation | Complete |
| Parking Requirement Analysis | Complete |
| Exact Front Yard Setback | Unresolved — site context required |
| Exact Side Yard Setback | Unresolved — site context required |
| Exact Building Footprint | Unresolved |
| Final Preliminary GFA | Unresolved |
| Human Judgment Points | Identified |
| Future Tool Requirements | Identified |
