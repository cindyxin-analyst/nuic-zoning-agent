# Case B — 127–129 Warner Ave / Jackson Hill Redevelopment Plan / Zone 1

## Case Status

Status:
Phase 1 Manual Workflow Validation — Complete with Open Items

Case Type:
Parcel-Specific Redevelopment Plan Case

Primary Objective:
Validate the workflow for analyzing a specific parcel located within a redevelopment plan that contains multiple internal regulatory districts.

This case tests the following workflow:

Address
→ Parcel
→ Redevelopment Plan
→ Internal Regulatory District
→ Applicable Plan Zone
→ Zone-Specific Regulations
→ Partial Preliminary Development Envelope

---

## 1. Address Resolution

Input Address:
127–129 Warner Ave, Jersey City, NJ

Normalized Address:
127–129 Warner Ave, Jersey City, NJ

Search Result:
The address search returned a parcel record for 127–129 WARNER AVE.

Map Location Found:
Yes

Multiple Candidate Results:
No ambiguity observed in the final selected parcel.

Matched Parcel Address:
127–129 WARNER AVE.

Notes:
The address was successfully resolved to a parcel-level result in the Jersey City map interface.

The final selected parcel record directly matches the searched property address.

---

## 2. Initial Parcel Identification

Address:
127–129 Warner Ave, Jersey City, NJ

Block:
27001

Lot:
9

Additional Lots:
None identified in the current parcel search.

Building Description:
PAVED PARKING

Lot Description:
28 × 164 IRR

Owner Name:
HEAVENLY TEMPLE CHURCH OF GOD

Parcel Geometry:
Irregular, based on the lot description showing "IRR."

Corner Lot:
To be verified.

Irregular Geometry:
Yes — indicated by "IRR" in the lot description.

Multiple Parcels:
No indication of multiple parcels in the current selected parcel record.

Primary Source:
Jersey City Zoning Map — Parcel Information & Statistics panel

Cross-check Source:
Pending independent parcel or tax-record verification.

Confidence:
Medium-High

Notes:
The parcel is identified as Block 27001, Lot 9.

The lot description is 28 × 164 IRR. Because the parcel is marked irregular, a simple rectangular lot-area calculation should be treated as an approximation only unless verified by tax map, parcel geometry, or GIS area data.

---

## 3. Parcel Cross-check

Status:
Pending

Reason:
A second official parcel or tax source has not yet been used to verify the Address ↔ Block ↔ Lot relationship.

| Field | Primary Source | Cross-check Source | Match |
|---|---|---|---|
| Address | 127–129 Warner Ave | Pending | Pending |
| Block | 27001 | Pending | Pending |
| Lot | 9 | Pending | Pending |
| Lot Description | 28 × 164 IRR | Pending | Pending |
| Owner | Heavenly Temple Church of God | Pending | Pending |

Current Validation Status:
Pending second-source verification.

Current Confidence:
Medium-High

Next Action:
Verify the parcel through Jersey City Tax Map, Tax Assessor resources, or another official parcel source.

---

## 4. Redevelopment Plan Resolution

Redevelopment Plan:
Jackson Hill Redevelopment Plan

Framework Type:
Redevelopment Plan

Plan Number on Zoning Map:
94

GIS Date Adopted:
2016/9/13

Plan Area Displayed:
84.85 acres

Plan Area Displayed in Square Feet:
3,695,870 SF

Plan-Level Resolution:
Complete

Confidence:
High

Notes:
The selected parcel is located within the Jackson Hill Redevelopment Plan area according to the Jersey City map redevelopment-plan layer.

The GIS layer displays a plan adoption date of 2016/9/13. The governing PDF document states that the Jackson Hill Redevelopment Plan was adopted September 14, 2016 and amended May 26, 2021 and June 12, 2024.

This date discrepancy should be retained as a source-consistency note, but it does not prevent use of the current amended plan document for rule extraction.

---

## 5. Internal Zone Resolution

Redevelopment District Name:
Neighborhood Mixed Use

Corresponding Plan Zone:
Zone 1

Applicable Regulatory Section:
Section IX.A — Zone 1: Neighborhood Mixed Use

Observed Workflow:

Address search
→ Parcel selected
→ Redevelopment Plan layer identifies Jackson Hill
→ Redevelopment District layer identifies Neighborhood Mixed Use
→ Plan document crosswalk confirms Neighborhood Mixed Use = Zone 1
→ Zone 1 regulations apply

Internal Zone Resolution Status:
Complete

Confidence:
High

Key Finding:
Redevelopment Plan identification alone is not sufficient.

The workflow must resolve both:

1. Applicable Redevelopment Plan
2. Applicable Internal Regulatory District / Zone

For this parcel, the resolved chain is:

127–129 Warner Ave
→ Block 27001 / Lot 9
→ Jackson Hill Redevelopment Plan
→ Neighborhood Mixed Use
→ Zone 1
→ Section IX.A regulations

---

## 6. Document Resolution

Document Name:
Jackson Hill Redevelopment Plan

Document Type:
Redevelopment Plan

Current Document Used:
Jackson Hill Redevelopment Plan, amended through June 12, 2024

Original Adoption:
September 14, 2016

Amendment History Identified:
- May 26, 2021
- June 12, 2024

Applicable Internal District:
Neighborhood Mixed Use

Applicable Zone:
Zone 1

Primary Applicable Section:
Section IX.A — Zone 1: Neighborhood Mixed Use

Supporting Sections:
- Section VIII — General Land Use Regulations for All Zones
- Section IX.A.7 — Lot Size and Dimension Requirements
- Section IX.A.8 — Density and Height Requirements
- Section IX.A.9 — Yard and Coverage Requirements
- Section IX.A.10 — Automobile Parking Requirements
- Map 1 — Boundary Map
- Map 2 — Land Use Map
- Map 3 — Acquisition Map, if acquisition status is relevant

Document Resolution Status:
Complete

Confidence:
High

Notes:
The governing document is the Jackson Hill Redevelopment Plan, not the base zoning ordinance, for purposes of this redevelopment-plan analysis.

---

## 7. Regulation Extraction

### 7.1 Applicable Regulatory Category

Applicable Redevelopment District:
Neighborhood Mixed Use

Corresponding Zone:
Zone 1

Primary Regulatory Section:
Section IX.A

Purpose of Zone:
Zone 1 is intended to continue the main-street commercial building pattern and ground-floor retail character of the corridor while allowing new construction and increased housing and employment opportunities on larger lots.

Evidence Type:
Source Fact

Confidence:
High

---

### 7.2 Principal Permitted Uses

Zone 1 permits the following principal uses, subject to the requirements of Section VIII:

- Residential above the ground floor
- Residential within ground-floor areas greater than 35 feet from specified rights-of-way
- Retail sales of goods and services
- Financial services
- Offices
- Professional offices
- Restaurants, categories one and two
- Cafes
- Medical offices above the ground floor, with specified exception
- Child and adult day care centers above the ground floor
- Art galleries
- Theaters
- Artist studio workspaces
- Community facilities / centers
- Business incubators
- Health clubs / gyms
- Any combination of the above

Preliminary Use Interpretation:
Mixed-use development may be permitted in Zone 1, subject to ground-floor use restrictions and other applicable requirements.

Evidence Type:
Source Fact

Confidence:
High

---

### 7.3 Accessory Uses

Permitted accessory uses include:

- Enclosed parking and loading
- Surface parking
- Landscape features
- Improved open space
- Signs
- Sidewalk cafe, where sidewalk width permits

Evidence Type:
Source Fact

Confidence:
High

---

### 7.4 Prohibited Uses

Zone 1 prohibits:

- Drive-throughs for restaurants, banks, pharmacies, and other drive-through uses, except legally pre-existing drive-throughs subject to Section VIII
- Gas stations
- Service stations
- Auto repair
- Auto body shops
- Other automobile-related uses, except car-share programs
- Billboards
- Funeral homes and mortuary services

Additional ground-floor prohibited uses along specified streets include:

- Social welfare facilities or offices
- Drug addiction clinics
- Soup kitchens
- Temporary, transitional, or indigent housing
- Prisoner re-entry programs
- Day care facilities

Evidence Type:
Source Fact

Confidence:
High

---

## 8. Parcel Inputs

Lot Width:
28 ft

Lot Depth:
164 ft

Lot Shape:
Irregular

Lot Description:
28 × 164 IRR

Approximate Parcel Area:

28 ft × 164 ft
= 4,592 SF

Calculated Parcel Area:
Approximately 4,592 SF

Important Limitation:
Because the parcel is marked irregular, this is a rough rectangular approximation only.

The exact parcel area should be verified through:

- Tax Map;
- GIS parcel geometry;
- official parcel area data;
- survey;
- or another reliable parcel source.

Evidence Type:
Parcel Data + Approximate Calculation

Confidence:
Medium

Reason:
The lot dimensions are available, but irregular geometry prevents a high-confidence area calculation from dimensions alone.

---

## 9. Lot Size and Dimension Requirements

Zone 1 Rule Structure:

Existing lots:
All existing lots are conforming lots but may not be reduced in size.

Subdivisions or lot consolidations must conform to the following minimum standards:

- Minimum lot area: 2,500 SF
- Minimum lot width: 25 ft
- Minimum lot depth: 100 ft
- Maximum Shape Factor: 28

Parcel-Specific Interpretation:

Current lot width:
28 ft

Current lot depth:
164 ft

Approximate lot area:
4,592 SF

Preliminary Finding:
The parcel appears to exceed the Zone 1 minimum subdivision thresholds for lot width, lot depth, and lot area.

Important Limitation:
Because the parcel is irregular, shape factor and exact lot area should be verified before making a final subdivision or consolidation-related conclusion.

Evidence Type:
Source Rule + Parcel Comparison

Confidence:
Medium-High

---

## 10. Density and Height Requirements

Zone 1 does not regulate density by FAR or units per acre.

Instead, the plan defines a building envelope depending on site size and shape.

### 10.1 Standard Graduated Density Table

| Lot Area | Minimum Building Height | Maximum Building Height |
|---|---:|---:|
| 0–3,999 SF | 3 stories / 35 ft | 4 stories / 45 ft |
| 4,000–8,999 SF | 3 stories / 35 ft | 5 stories / 55 ft |
| 9,000–19,999 SF | 4 stories / 45 ft | 6 stories / 65 ft |
| 20,000+ SF | 4 stories / 45 ft | 8 stories / 85 ft |

### 10.2 Transit Proximity Bonus Table

If the lot is partly or wholly within 1,000 feet of a Hudson-Bergen Light Rail Station, the following table may apply:

| Lot Area | Minimum Building Height | Maximum Building Height |
|---|---:|---:|
| 0–8,999 SF | 2 stories / 25 ft | 6 stories / 65 ft |
| 9,000+ SF | 4 stories / 45 ft | 8 stories / 85 ft |

---

### 10.3 Parcel-Specific Height Branch

Approximate Parcel Area:
4,592 SF

Standard Table Category:
4,000–8,999 SF

Standard Maximum Building Height:
5 stories / 55 ft

Standard Minimum Building Height:
3 stories / 35 ft

Transit Proximity Status:
Unresolved

Transit Bonus Potential:
If the parcel is verified as partly or wholly within 1,000 feet of a Hudson-Bergen Light Rail Station, the applicable maximum height could instead be 6 stories / 65 ft under the Transit Proximity Bonus table.

Current Height Finding:
Standard height branch can be identified using approximate parcel area, but final height conclusion requires transit-proximity verification.

Confidence:
Medium

Reason:
The approximate area places the parcel within the 4,000–8,999 SF standard category, but exact parcel area and transit-proximity status remain open items.

---

## 11. Yard and Coverage Requirements

### 11.1 Front Yard / Sidewalk Requirement

Applicable Rule:
Required front yard setback must be sufficient to provide a minimum sidewalk width measured from the ground-floor building facade to the existing curb line.

For Zone 1:

| Building Height | Minimum Sidewalk Width |
|---|---:|
| 5 stories or less | Prevailing width or minimum of 8 ft |
| 6 stories or more | 10 ft |
| 6 stories or more along Monticello Ave, MLK Drive, Communipaw Ave, Ocean Ave, or Kearney Ave | 15 ft |

Parcel-Specific Finding:
The parcel's standard height branch is 5 stories / 55 ft based on approximate area.

Therefore, the applicable sidewalk width requirement appears to be prevailing width or minimum 8 ft, unless a higher height branch is triggered through transit proximity or another verified condition.

Existing Sidewalk Width:
Unresolved

Exact Front Setback:
Unresolved

Reason:
The exact front setback requires the existing sidewalk width or curb-to-facade condition.

Confidence:
Medium

---

### 11.2 Side Yard

Applicable Rule:
Minimum side yard setback: no requirement.

Parcel-Specific Finding:
No side yard appears required under Zone 1 rules.

Confidence:
High

---

### 11.3 Rear Yard and Building Stepbacks

Applicable Rule Structure:

- Ground floor level shall not extend greater than 95 ft from any right-of-way fronting the subject property.
- All floor levels above the ground floor shall not extend greater than 85 ft from any right-of-way fronting the subject property.
- All floor levels above the ground floor where parking is provided shall not extend greater than 95 ft from any right-of-way fronting the subject property.
- Through lots may allow ground floor to cover 100% of the lot with no yards.
- Oversized lots greater than 100 ft in depth have a special rule: no floor area shall be required to be more than 15 ft from a property line.
- Buildings occupying an entire block have no rear yard or rear building stepback requirements.

Parcel-Specific Finding:
The lot depth is approximately 164 ft, which exceeds 100 ft.

Potential Oversized-Lot Rule:
Because the lot depth appears greater than 100 ft, the oversized-lot provision may be relevant.

Current Status:
Partial rule extraction complete.

Exact ground-floor and upper-floor building depth requires further interpretation because the parcel is irregular and may be subject to the oversized-lot provision.

Confidence:
Medium

---

## 12. Automobile Parking Requirements

Applicable Rule Structure:

1. Curb cuts are prohibited on Martin Luther King Jr. Drive, Monticello Avenue, Ocean Avenue, and Communipaw Avenue.
2. Curb cuts are only permitted to access off-street parking facilities with a minimum of 6 spaces.
3. Minimum parking is required for lots greater than 8,999 SF.
4. Maximum parking standards apply for all lot sizes.

Approximate Parcel Area:
4,592 SF

Parking Minimum Finding:
Because the parcel appears to be below 8,999 SF, the Zone 1 minimum parking requirement for lots greater than 8,999 SF does not appear to apply.

Potential Curb-Cut Issue:
The parcel is on Warner Ave, not one of the listed curb-cut-prohibited streets in the extracted Zone 1 rule text. However, site access and curb-cut permissibility should still be verified through site context and any applicable LDO provisions.

Current Parking Conclusion:
No minimum parking requirement is identified from the Zone 1 rule branch for lots greater than 8,999 SF.

Confidence:
Medium

Reason:
The approximate lot area is below the minimum-parking threshold, but exact parcel area and access conditions should be verified.

---

## 13. Preliminary Development Envelope Calculation

### 13.1 Calculation Status

Resolved:

- Address
- Block
- Lot
- Redevelopment Plan
- Internal Regulatory District
- Applicable Zone
- Applicable regulatory section
- Approximate parcel dimensions
- Approximate parcel area
- Standard height category
- Side yard rule
- Basic parking threshold condition

Unresolved:

- exact parcel area;
- parcel shape factor;
- exact parcel geometry;
- transit proximity status;
- existing sidewalk width;
- exact front setback;
- exact ground-floor footprint;
- exact upper-floor footprint;
- effect of oversized-lot provision;
- final preliminary GFA.

---

### 13.2 Approximate Parcel Area

Lot Width:
28 ft

Lot Depth:
164 ft

Approximate Calculation:

28 ft × 164 ft
= 4,592 SF

Important Limitation:
Because the parcel is irregular, this area should be treated as a rough screening estimate only.

---

### 13.3 Standard Height Branch

Approximate Parcel Area:
4,592 SF

Standard Zone 1 Category:
4,000–8,999 SF

Standard Minimum Height:
3 stories / 35 ft

Standard Maximum Height:
5 stories / 55 ft

Transit Proximity Bonus:
Unresolved

If transit proximity applies:
0–8,999 SF may allow up to 6 stories / 65 ft.

Current Finding:
Standard branch suggests 5 stories / 55 ft maximum, but final height conclusion requires transit-proximity verification.

---

### 13.4 Ground-Floor and Upper-Floor Depth

Rule Inputs:

Ground floor:
Maximum extension from right-of-way = 95 ft

Upper floors:
Maximum extension from right-of-way = 85 ft

Parking floors above ground floor:
Maximum extension from right-of-way = 95 ft

Lot depth:
Approximately 164 ft

Initial Interpretation:
The ground-floor and upper-floor development envelopes are not identical.

A simple calculation of:

Lot Area × Number of Stories

would be misleading because the plan regulates floor depth and stepbacks.

Current Status:
Partial envelope only.

Exact footprint and GFA should not be generated until the parcel geometry, front setback, and oversized-lot interpretation are resolved.

---

## 14. Constraints and Opportunities

### Potential Constraints

- Irregular parcel geometry
- Narrow lot width
- Need to verify exact parcel area
- Need to verify transit proximity
- Need to verify sidewalk / front setback condition
- Upper-floor depth limitation
- Possible oversized-lot rule interpretation
- Existing paved parking condition may require redevelopment review
- Parking access and curb-cut conditions require additional verification

### Potential Opportunities

- Parcel is located in Jackson Hill Redevelopment Plan
- Parcel is within Zone 1 — Neighborhood Mixed Use
- Mixed-use development may be permitted
- Standard height branch may allow up to 5 stories / 55 ft based on approximate area
- Potential transit proximity bonus could allow a different height branch if verified
- Side yard has no minimum requirement under Zone 1
- Existing lot appears to be treated as conforming

---

## 15. Source Evidence

### GIS / Map Evidence

- Parcel Address: 127–129 Warner Ave
- Block: 27001
- Lot: 9
- Lot Description: 28 × 164 IRR
- Owner: Heavenly Temple Church of God
- Redevelopment Plan: Jackson Hill
- Redevelopment District: Neighborhood Mixed Use
- Building Description: Paved Parking

### Governing Document Evidence

- Jackson Hill Redevelopment Plan
- Amended through June 12, 2024
- Section IX.A — Zone 1: Neighborhood Mixed Use
- Zone 1 lot requirements
- Zone 1 graduated height table
- Zone 1 transit proximity bonus table
- Zone 1 yard and coverage requirements
- Zone 1 automobile parking requirements
- Map 1 — Boundary Map
- Map 2 — Land Use Map
- Map 3 — Acquisition Map, if relevant

---

## 16. Confidence and Ambiguities

Overall Confidence:
Medium-High

High Confidence Items:

- Address resolved to parcel
- Parcel identified as Block 27001 / Lot 9
- Redevelopment Plan identified as Jackson Hill
- Redevelopment District identified as Neighborhood Mixed Use
- Neighborhood Mixed Use corresponds to Zone 1
- Governing document identified
- Zone 1 rule section identified

Medium Confidence Items:

- Approximate parcel area
- Standard height category
- Parking minimum interpretation
- Partial development envelope

Low / Unresolved Items:

- exact parcel area;
- exact parcel geometry;
- parcel cross-check;
- transit proximity status;
- existing sidewalk width;
- exact front setback;
- final building footprint;
- final preliminary GFA.

---

## 17. Human Judgment Points

### HJP-01: Irregular Parcel Area

Decision:
Determine whether the approximate 28 × 164 calculation is sufficient or whether official GIS parcel area is required.

Current Status:
Unresolved.

Future Tool Requirement:
Parcel Geometry Resolver / GIS Area Calculator

---

### HJP-02: Transit Proximity Bonus

Decision:
Determine whether the parcel is partly or wholly within 1,000 ft of a Hudson-Bergen Light Rail Station.

Current Status:
Unresolved.

Future Tool Requirement:
Spatial Distance / Transit Proximity Resolver

---

### HJP-03: Front Yard Setback

Decision:
Determine exact front setback based on required sidewalk width and existing sidewalk condition.

Current Status:
Unresolved.

Future Tool Requirement:
Site Context Resolver

---

### HJP-04: Oversized-Lot Provision

Decision:
Determine how the oversized-lot rule applies to a narrow but deep irregular parcel.

Current Status:
Requires interpretation.

Future Tool Requirement:
Conditional Rule Analyzer + Human Review Gate

---

### HJP-05: Envelope Calculation

Decision:
Determine whether enough information is available to calculate a reliable GFA indicator.

Current Status:
No.

Reason:
Ground-floor and upper-floor envelopes differ, and exact parcel geometry / front setback remain unresolved.

Future Tool Requirement:
Envelope Calculator with stop conditions

---

## 18. Future Tool Requirements Identified

This case requires the following future Agent capabilities:

1. Address Resolver
2. Parcel Resolver
3. Parcel Validator
4. Redevelopment Plan Resolver
5. Internal Zone Resolver
6. Document Resolver
7. Regulation Retriever
8. Conditional Rule Analyzer
9. Spatial Transit Proximity Resolver
10. Parcel Geometry / Area Calculator
11. Site Context Resolver
12. Rules Engine
13. Partial Envelope Calculator
14. Gap Detector
15. Confidence Evaluator

---

## 19. Case B Lessons Learned

### Workflow Finding 1

A redevelopment-plan property analysis requires multiple levels of
regulatory resolution:

Address
→ Parcel
→ Redevelopment Plan
→ Internal District
→ Plan Zone
→ Applicable Regulation Section

---

### Workflow Finding 2

An irregular parcel should not be reduced to a simple width × depth
calculation when the parcel record explicitly identifies irregular geometry.

---

### Workflow Finding 3

Zone 1 height cannot be determined from zoning designation alone.

The decision may require:

- verified parcel area;
- transit-proximity status;
- correct table selection;
- correct threshold-category selection.

---

### Workflow Finding 4

A redevelopment plan may define different horizontal envelopes
for different building levels.

Therefore:

Ground Floor Footprint
≠
Upper Floor Footprint

and a simple:

Footprint × Stories

calculation may be invalid.

---

### Workflow Finding 5

Existing physical conditions must be distinguished from future zoning rights.

For example:

Existing Site Description:
PAVED PARKING

does not automatically mean:

Future Surface Parking:
Permitted By Right

The regulatory use classification must be separately evaluated.

---

### Workflow Finding 6

The Agent should return a partial result when the governing rule is known
but a required site input is unavailable.

Correct behavior:

Known Rules
+
Known Parcel Facts
+
Missing Inputs
→ Partial Assessment
→ Explicit Open Items

Incorrect behavior:

Missing Input
→ Guess
→ False Precision