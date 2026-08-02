# NUIC Zoning Feasibility Agent
# Manual Research Workflow

## 1. Purpose

This document defines the manual research workflow used to perform
preliminary zoning and development-feasibility analysis for properties
in Jersey City, New Jersey.

The workflow was developed through three Phase 1 validation cases:

- Case A — 285 Liberty Avenue
  Base Zoning District Case

- Case B — 127–129 Warner Avenue
  Parcel-Specific Redevelopment Plan Case with Irregular Geometry
  and Conditional Spatial Rules

- Case C — 2859 Kennedy Boulevard
  Parcel-Specific Redevelopment Plan Case with Internal Zone Resolution,
  Stepbacks, Parking Rules, and Map-Based Dependencies

The purpose of this workflow is to:

1. Reconstruct the current human zoning research process.
2. Identify the data required at each stage.
3. Separate direct source facts from calculations and interpretations.
4. Identify conditional rules and their required inputs.
5. Identify where spatial analysis or site-context information is required.
6. Establish stop conditions when data is missing.
7. Support partial results instead of unsupported conclusions.
8. Translate the manual process into future Agent capabilities and tools.

The workflow should be manually validated before automation.

## 2. Core Research Principles

### Principle 1 — Start With the Property, Not the PDF

The research process should begin with the property address and parcel,
not with a zoning document.

Correct order:

Address
→ Parcel
→ Regulatory Framework
→ Applicable Zone
→ Governing Document
→ Applicable Rules

Incorrect order:

Search PDF
→ Find a zoning number
→ Assume it applies to the property

The Agent must establish geographic and regulatory applicability before
extracting development standards.


### Principle 2 — Parcel Identity Must Be Confirmed

A search result or nearby map selection should not automatically be accepted
as the correct parcel.

The minimum identity chain is:

Input Address
↔ Parcel Address
↔ Block
↔ Lot

Where parcel identity materially affects the feasibility analysis,
the parcel should be cross-checked using another official source.

If a mismatch occurs:

1. stop parcel-specific analysis;
2. reject the mismatched parcel;
3. investigate whether the issue is:
   - nearby parcel selection;
   - alternative addressing;
   - corner-lot addressing;
   - address range;
   - multiple parcels;
   - parcel assemblage.


### Principle 3 — Base Zoning and Redevelopment Plans Require Different Paths

Base Zoning path:

Address
→ Parcel
→ Base Zoning District
→ Land Development Ordinance
→ Applicable District Standards

Redevelopment Plan path:

Address
→ Parcel
→ Redevelopment Plan
→ Internal Regulatory District
→ Applicable Plan Zone
→ Applicable Zone-Specific Regulations

Identifying a redevelopment plan is not sufficient by itself.

The internal regulatory district or zone must also be resolved.


### Principle 4 — Regulation Extraction Must Be Parcel-Specific

Do not copy every zoning rule from the governing document.

Extract only regulations relevant to:

- the verified parcel;
- the verified zoning district;
- the applicable internal redevelopment-plan zone;
- the proposed or evaluated use type;
- applicable lot-area and lot-width thresholds;
- applicable map-based conditions;
- applicable special conditions.

The Agent should retrieve a structured rule set, not merely a collection
of PDF excerpts.


### Principle 5 — Conditional Rules Must Be Explicit

A zoning rule may depend on:

- parcel area;
- lot width;
- lot depth;
- parcel geometry;
- building form;
- adjacent building line;
- adjacent side-yard conditions;
- transit proximity;
- internal redevelopment zone;
- street frontage;
- required sidewalk width;
- existing sidewalk width;
- corner-lot status;
- required retail frontage;
- parcel consolidation;
- split-zone conditions;
- parking access;
- curb-cut eligibility;
- building height;
- number of stories.

The workflow must identify these dependencies before selecting a final rule.


### Principle 6 — Irregular Parcels Require Geometry Validation

A parcel description such as:

28 × 164 IRR

must not automatically be treated as:

Parcel Area = 28 × 164 = 4,592 SF

when the parcel is explicitly identified as irregular.

The multiplication may be used only as an approximate screening value.

For rule branches that depend on exact parcel area, use:

1. official parcel area;
2. GIS parcel geometry;
3. Tax Map geometry;
4. survey information;
5. another authoritative parcel-area source.


### Principle 7 — Do Not Guess Missing Inputs

When an applicable regulation is known but an input is missing:

1. return the verified rule;
2. identify the missing input;
3. explain why it matters;
4. complete unaffected calculations;
5. return a partial assessment;
6. stop the affected calculation.

Example:

Known:
Required sidewalk rule

Unknown:
Existing sidewalk width

Correct Output:
Exact front setback unresolved

Incorrect Output:
Estimate sidewalk width from a photograph and produce a false setback number.


### Principle 8 — Different Floors May Have Different Envelopes

The workflow must not assume:

Building Footprint × Number of Stories = Preliminary GFA

unless the rules support equal floor plates.

Some regulations create:

Ground Floor Envelope
≠
Upper Floor Envelope

because of:

- rear stepbacks;
- front stepbacks;
- tower setbacks;
- parking-floor exceptions;
- maximum floor-depth requirements.

The Envelope Calculator must model floor-specific geometry where required.


### Principle 9 — Existing Condition Is Not the Same as Future Entitlement

Examples:

Existing Site:
Paved Parking

does not automatically mean:

Future Surface Parking:
Permitted By Right

Similarly:

Approved Development Proposal

does not automatically mean:

By-Right Development Envelope

The workflow must distinguish:

Existing Condition
vs.
Permitted Use
vs.
Conditional Use
vs.
Bonus-Supported Development
vs.
Deviation / Variance
vs.
Approved Project


### Principle 10 — Evidence Must Be Classified

Every material finding should be classified as one of the following:

1. Source Fact
2. Deterministic Calculation
3. Conditional Finding
4. Spatial Finding
5. Site-Context Observation
6. Interpretation
7. Assumption
8. Unresolved Item

Formal validation calculations should not use unverified assumptions
as if they were source facts.

---

## 3. Source Hierarchy

The research workflow follows a source hierarchy.

Different sources serve different purposes and should not automatically
be treated as interchangeable.


### Tier 1 — Discovery and Spatial Resolution Sources

1. Jersey City Interactive Zoning Map
2. Jersey City Official Zoning Map
3. Official Redevelopment Plan Boundary Maps
4. Official Redevelopment District / Land Use Maps
5. Official Overlay Maps
6. Official Bonus, Transit, Retail, Sidewalk, Circulation,
   or other regulatory maps contained in governing plans

Primary Uses:

- locate an address;
- locate a parcel;
- identify Block and Lot candidates;
- identify a base zoning district;
- identify a redevelopment plan;
- identify an internal regulatory district;
- identify possible map-based regulatory conditions.

Important:

Discovery sources identify the regulatory path.

A map result should be cross-referenced with the governing regulation
before a material zoning conclusion is made.


### Tier 2 — Parcel Verification and Geometry Sources

1. Jersey City Tax Assessor resources
2. Jersey City Tax Map
3. Official Parcel Map Information
4. Official GIS parcel geometry
5. Official property records
6. Survey information, where available

Primary Verification Fields:

- Parcel Address
- Block
- Lot
- Additional Lots
- Lot Description
- Parcel Area
- Lot Width
- Lot Depth
- Parcel Geometry
- Ownership Information

Recommended Validation Chain:

Address
↔ Parcel Address
↔ Block
↔ Lot
↔ Parcel Geometry

Special Rule:

If parcel geometry is marked irregular, dimensions should not be treated
as sufficient evidence of exact parcel area.


### Tier 3 — Governing Regulation Sources

1. Current Jersey City Land Development Ordinance
2. Applicable Redevelopment Plan
3. Current Plan Amendments
4. Applicable Internal Zone or Subdistrict Regulations
5. Applicable Overlays
6. Bonus Provisions
7. Site-Specific Regulations
8. Governing maps incorporated into the regulatory document
9. Referenced municipal-code provisions

Primary Uses:

- permitted uses;
- conditional uses;
- prohibited uses;
- height;
- stories;
- FAR;
- building coverage;
- lot coverage;
- front, side, and rear yards;
- stepbacks;
- parking;
- density;
- sidewalk requirements;
- frontage requirements;
- affordable housing requirements;
- bonus eligibility;
- site-specific conditions.

Before applying a rule, confirm:

1. the correct governing document;
2. the current applicable version;
3. the applicable zone;
4. the applicable regulatory section;
5. relevant general provisions;
6. relevant map dependencies.


### Tier 4 — Validation Sources

1. Planning Board agendas
2. Planning Board applications
3. Planning staff reports
4. Approved site plans
5. Planning Board resolutions
6. Publicly available application materials

Primary Uses:

- compare manual findings with actual development applications;
- understand how zoning rules were applied;
- identify requested deviations or variances;
- understand property development history;
- validate interpretation.

Important:

Planning applications and approvals should not automatically be treated
as evidence of by-right development capacity.

The workflow must distinguish:

By-Right Standard
vs.
Bonus-Supported Standard
vs.
Deviation or Variance
vs.
Proposed Project
vs.
Approved Project


### Tier 5 — Secondary Sources

Third-party websites may assist discovery but should not be treated
as governing zoning evidence.

Examples:

- commercial real estate websites;
- brokerage materials;
- property listing websites;
- news articles;
- commercial databases;
- general web search results.

Secondary sources may assist with:

- discovering alternate property names;
- discovering potential addresses;
- identifying development history;
- identifying potential ownership or project context;
- locating leads for further official research.

Any material zoning conclusion discovered through a secondary source
must be independently verified against an authoritative source.

## 4. Evidence Quality Rules

### High Reliability

Examples:

- official zoning ordinance;
- current redevelopment plan;
- official amendment;
- official GIS regulatory layer;
- official parcel record;
- official tax map.

May support:

- Source Fact
- High-Confidence Rule Finding


### Medium Reliability

Examples:

- map interpretation requiring spatial cross-reference;
- site photographs;
- calculated area from apparently rectangular parcel dimensions;
- parcel dimensions without polygon validation.

May support:

- Screening Calculation
- Spatial Finding
- Site-Context Observation
- Medium-Confidence Finding


### Low Reliability

Examples:

- unverified third-party listing;
- visual dimensional estimate;
- oral recollection not verified by source evidence;
- approximate geometry for irregular parcels.

May support:

- Discovery Lead
- Research Question

Must not support final parcel-specific zoning calculations.

## 5. Master Workflow Overview

User Input
↓
Address Resolution
↓
Parcel Identification
↓
Parcel Cross-check
↓
Parcel Geometry Quality Check
↓
Regulatory Framework Resolution
↓
Base Zoning or Redevelopment Plan Branch
↓
Internal Zone Resolution, if applicable
↓
Document and Version Resolution
↓
Applicable Section Resolution
↓
Structured Regulation Extraction
↓
Conditional Dependency Identification
↓
Spatial Condition Resolution
↓
Site Context Resolution
↓
Applicable Rule Branch Selection
↓
Deterministic Calculation
↓
Floor-by-Floor Envelope Construction
↓
Constraints and Opportunities Analysis
↓
Gap Detection
↓
Evidence Packaging
↓
Confidence Assessment
↓
Human Review

## 6. Step-by-Step Manual Workflow

### Step 1 — Address Resolution

Purpose:
Resolve the user-provided street address to the correct property location.

Human Actions:

1. Enter the address in the Jersey City Interactive Zoning Map.
2. Review the search result.
3. Allow the map to zoom to the location.
4. Select the parcel.
5. Compare the parcel popup address with the input address.
6. Reject mismatched nearby parcels.

Record:

Input Address:
Normalized Address:
Matched Parcel Address:
Map Location Found:
Multiple Candidate Results:
Address Match:
Notes:

Output:

- normalized address;
- geographic location;
- parcel candidate;
- address-match status;
- confidence level.

Future Tool:
Address Resolver

### Step 2 — Parcel Identification

Purpose:
Identify the tax parcel associated with the resolved address.

Record:

Parcel Address:
Block:
Lot:
Additional Lots:
Building Description:
Owner:
Lot Description:
Lot Width:
Lot Depth:
Parcel Area:
Parcel Geometry:
Irregular Geometry:
Corner Lot:
Multiple Parcels:

Human Actions:

1. Select the parcel.
2. Open Parcel Information & Statistics.
3. Record Block and Lot.
4. Record lot description and ownership.
5. Inspect parcel shape.
6. determine whether the current analysis concerns:
   - one parcel;
   - multiple parcels;
   - a consolidated development site.

Future Tool:
Parcel Resolver

### Step 3 — Parcel Cross-check

Purpose:
Prevent analysis of the wrong parcel.

Verification Table:

| Field | Primary Source | Cross-check Source | Match |
|---|---|---|---|
| Address | | | |
| Block | | | |
| Lot | | | |
| Lot Description | | | |
| Owner | | | |

Decision:

If Address, Block, and Lot match:
→ Continue

If values conflict:
→ Investigate
→ Do not proceed with parcel-specific calculations

Future Tool:
Parcel Validator

### Step 4 — Parcel Geometry Quality Check

Purpose:
Determine whether parcel dimensions are sufficient for reliable area
and envelope calculations.

Possible Geometry Types:

- Rectangular
- Approximately Rectangular
- Irregular
- Unknown

Decision Logic:

If clearly rectangular:
Width × Depth may be used as a deterministic area calculation.

If irregular:
Width × Depth may only be used as an approximate screening value.

If exact parcel area determines a zoning threshold:
Official area or parcel geometry is required.

Record:

Geometry Type:
Official Area Available:
Approximate Area:
Exact Area Required:
Calculation Reliability:
Additional Source Required:

Future Tool:
Parcel Geometry Resolver / GIS Area Calculator

### Step 5 — Regulatory Framework Resolution

Purpose:
Determine the primary regulatory framework.

Possible Results:

A. Base Zoning District
B. Redevelopment Plan
C. Overlay or Special Condition
D. Multiple Regulatory Frameworks
E. Unresolved

Record:

Base Zoning District:
Redevelopment Plan:
Overlay:
Special Condition:
Primary Regulatory Framework:
Confidence:

Decision:

If Base Zoning:
→ Resolve applicable LDO section

If Redevelopment Plan:
→ Continue to Internal Zone Resolution

Future Tool:
Zoning Framework Resolver

### Step 6 — Internal Zone Resolution

Purpose:
Determine which internal regulatory zone applies within a
Redevelopment Plan.

Human Actions:

1. Identify the applicable Redevelopment Plan.
2. Open the Redevelopment District layer or Land Use Map.
3. Select the verified parcel location.
4. record the Redevelopment District Name.
5. Cross-reference the district name with the governing plan.
6. Identify the applicable Zone and regulatory section.

Record:

Redevelopment Plan:
Redevelopment District:
Corresponding Plan Zone:
Applicable Section:
Confidence:

Example Structure:

Parcel
→ Redevelopment Plan
→ Internal Regulatory District
→ Plan Zone
→ Applicable Section

Future Tool:
Internal Zone Resolver

### Step 7 — Document and Version Resolution

Purpose:
Locate the correct and current governing document.

Record:

Document Name:
Document Type:
Current Version:
Adoption Date:
Amendment History:
Applicable District:
Applicable Zone:
Applicable Section:
Supporting Sections:
Required Maps:
External Referenced Regulations:

Human Actions:

1. locate official governing document;
2. confirm amendment history;
3. confirm current version;
4. identify zone-specific section;
5. identify general provisions that also apply;
6. identify maps incorporated into the regulatory analysis.

Future Tool:
Document Resolver + Version Checker

### Step 8 — Structured Regulation Extraction

Purpose:
Convert governing regulations into structured rule fields.

Extract:

1. Permitted Principal Uses
2. Conditional Uses
3. Prohibited Uses
4. Existing-Lot Rules
5. Subdivision / Consolidation Standards
6. Minimum Lot Area
7. Minimum Lot Width
8. Minimum Lot Depth
9. Shape Factor
10. Maximum Stories
11. Maximum Height
12. Minimum Height
13. FAR, if applicable
14. Maximum Building Coverage
15. Maximum Lot Coverage
16. Front Yard Rules
17. Side Yard Rules
18. Rear Yard Rules
19. Stepbacks
20. Floor-Depth Controls
21. Parking Minimums
22. Parking Maximums
23. Parking Prohibitions
24. Curb-Cut Rules
25. Sidewalk Requirements
26. Transit Proximity Conditions
27. Bonus Provisions
28. Ground-Floor Requirements
29. Site-Specific Conditions

For each rule record:

Rule Name:
Rule Value:
Condition:
Dependency:
Applicable Section:
Source Location:
Map Dependency:
Evidence Type:
Confidence:

Future Tool:
Regulation Retriever

### Step 9 — Conditional Dependency Identification

Purpose:
Identify which rules can be immediately applied and which rules require
additional inputs.

For each rule, ask:

1. Does the rule depend on lot area?
2. Does it depend on lot width?
3. Does it depend on lot depth?
4. Does it depend on parcel geometry?
5. Does it depend on transit proximity?
6. Does it depend on building height?
7. Does it depend on building form?
8. Does it depend on neighboring structures?
9. Does it depend on street frontage?
10. Does it depend on a regulatory map?
11. Does it depend on existing sidewalk conditions?
12. Does it depend on parcel consolidation?
13. Does it depend on parking access?

Record:

Decision:
Required Inputs:
Available Inputs:
Missing Inputs:
Decision Logic:
Calculation Allowed:
Human Judgment Required:

Future Tool:
Conditional Rule Analyzer

### Step 10 — Spatial Condition Resolution

Purpose:
Resolve location-dependent regulations.

Possible Checks:

- parcel inside redevelopment-plan boundary;
- parcel inside internal zone;
- transit station proximity;
- corner bonus area;
- required retail frontage;
- required sidewalk width;
- circulation requirement;
- overlay condition;
- historic area;
- split-zone condition.

Workflow:

Parcel Geometry
→ Spatial Regulatory Layer
→ Intersect / Distance Check
→ Spatial Condition Result
→ Rule Branch Selection

Record:

Spatial Condition:
Map / Layer:
Result:
Confidence:
Manual Judgment Required:
Additional Verification Required:

Future Tool:
Spatial Rule Resolver

### Step 11 — Site Context Resolution

Purpose:
Resolve regulatory inputs that depend on surrounding physical conditions.

Possible Inputs:

- adjacent building line;
- adjacent side-yard condition;
- neighboring building type;
- existing sidewalk width;
- curb location;
- property line;
- existing building footprint;
- street access;
- curb cut;
- corner-lot status.

Evidence Sources May Include:

- official maps;
- surveys;
- dimensional site plans;
- GIS measurements;
- site photographs for qualitative context only.

Important:

A photograph may support qualitative observations but should not be used
to estimate regulatory dimensions without reliable measurement.

Future Tool:
Site Context Resolver

### Step 12 — Applicable Rule Branch Selection

Purpose:
Select the correct regulatory branch.

Example A:

Parcel Area
→ R-1 Lot-Size Category
→ Applicable Bulk Standard

Example B:

Verified Parcel Area
+
Transit Proximity
→ Standard Height Table or Transit Table
→ Applicable Area Category
→ Applicable Height Range

Example C:

Parcel Width
→ Parking Threshold Comparison
→ Parking Required / Not Required / Prohibited

Output:

Applicable Rule Branch:
Input Values:
Decision Logic:
Rejected Alternatives:
Confidence:

Future Tool:
Rules Engine

### Step 13 — Deterministic Calculation

Purpose:
Perform transparent calculations using verified or clearly classified inputs.

Examples:

Parcel Area
= Width × Depth

Rear Yard
= Lot Depth × Required Percentage

Maximum Coverage Area
= Parcel Area × Coverage Percentage

Height Category
= Rule Table Lookup

Parking Condition
= Lot Width or Area Threshold Comparison

Every calculation must record:

Formula:
Input Values:
Input Evidence Class:
Rule Source:
Result:
Rounding Method:
Limitations:

Important:

Approximate geometry inputs must produce an approximate result,
not a falsely precise result.

Future Tool:
Deterministic Calculator

### Step 14 — Floor-by-Floor Envelope Construction

Purpose:
Construct a preliminary regulatory envelope.

Evaluate separately where necessary:

- ground floor;
- upper floors;
- parking floors;
- tower base;
- tower;
- bonus floors.

Possible Outputs:

- parcel area;
- ground-floor footprint;
- upper-floor footprint;
- front setback;
- side setbacks;
- rear setback;
- stepbacks;
- maximum stories;
- maximum height;
- parking condition;
- preliminary GFA indicator.

Envelope Status:

A. Full Preliminary Envelope
B. Partial Preliminary Envelope
C. Envelope Unresolved

Important:

Do not calculate:

One Footprint × All Stories

when floor plate requirements differ by level.

Future Tool:
Envelope Calculator

### Step 15 — Constraints and Opportunities

Potential Constraints:

- narrow lot;
- irregular parcel geometry;
- exact area uncertainty;
- low height category;
- required front setback;
- stepbacks;
- floor-depth limitations;
- parking prohibition;
- curb-cut limitation;
- transit eligibility uncertainty;
- sidewalk requirement;
- historic restrictions;
- site-context dependency;
- split-zone complexity.

Potential Opportunities:

- mixed-use permissions;
- no minimum side-yard requirement;
- reduced or absent parking minimum;
- transit proximity opportunity;
- larger-site height category;
- consolidation potential;
- bonus provision;
- favorable redevelopment-plan provisions.

Opportunities must be labeled as:

Confirmed Opportunity

or

Conditional Opportunity

depending on whether eligibility has been verified.

Future Tool:
Feasibility Reasoner

### Step 16 — Gap Detection and Stop Conditions

Purpose:
Prevent unsupported conclusions.

Stop or return a partial result when:

1. Address cannot be resolved.
2. Parcel address does not match input address.
3. Block or Lot remains uncertain.
4. Parcel geometry is irregular and exact area determines a threshold.
5. Governing framework is unclear.
6. Redevelopment Plan is identified but internal zone is unresolved.
7. Document version is uncertain.
8. Required map-based condition is unresolved.
9. Multiple rule branches remain possible.
10. Required site-context input is unavailable.
11. Ground-floor and upper-floor geometry cannot be reliably calculated.
12. Source conflicts remain unresolved.

Record:

Missing Information:
Affected Finding:
Impact:
Next Verification Step:
Partial Result Allowed:
Confidence:

Future Tool:
Gap Detector

### Step 17 — Evidence Packaging

Every material conclusion should preserve the following evidence chain:

Address Evidence
↓
Parcel Evidence
↓
Regulatory Framework Evidence
↓
Internal Zone Evidence, if applicable
↓
Applicable Rule Evidence
↓
Conditional Branch Decision
↓
Calculation
↓
Conclusion

Output fields should distinguish:

- Source Fact
- Calculation
- Conditional Finding
- Spatial Finding
- Interpretation
- Assumption
- Unresolved Item

Future Tool:
Evidence Packager

### Step 18 — Confidence Assessment

High Confidence:

- correct parcel confirmed;
- authoritative regulatory source identified;
- applicable zone confirmed;
- rule is explicit;
- required input is verified;
- no material conflict exists.

Medium Confidence:

- framework is clear;
- some geometry or site context remains approximate;
- map interpretation is required;
- result is partial.

Low Confidence:

- parcel identity uncertain;
- geometry input unreliable;
- internal zone unresolved;
- rule applicability uncertain;
- required inputs missing;
- conclusion depends on unsupported assumptions.

Future Tool:
Confidence Evaluator

### Step 19 — Human Review Gate

Before the output is used for acquisition, entitlement, design,
underwriting, financing, or investment decisions, a human reviewer should confirm:

1. Parcel identity
2. Regulatory framework
3. Applicable zone
4. Document version
5. Material rule extraction
6. Conditional rule branch
7. Calculation inputs
8. Unresolved conditions
9. Confidence assessment
10. Source evidence

Future Component:
Human Review Gate



## 7. Workflow Branches Learned From Validation

### Branch A — Base Zoning Property Workflow

Validated by:
Case A — 285 Liberty Avenue

Workflow:

Exact Address
→ Parcel
→ Base Zoning District
→ LDO Section
→ Regulation Extraction
→ Lot-Size Rule Selection
→ Deterministic Calculations
→ Site-Context Dependencies
→ Partial Envelope

Key Findings:

- base zoning can be directly resolved to the LDO;
- some standards are deterministic;
- front and side yard rules may still require adjacent-site information;
- maximum lot coverage is not automatically equal to maximum building footprint;
- the Agent must stop before producing unsupported GFA.


### Branch B — Redevelopment Plan + Irregular Parcel Workflow

Validated by:
Case B — 127–129 Warner Avenue

Workflow:

Exact Address
→ Parcel
→ Geometry Quality Check
→ Jackson Hill Redevelopment Plan
→ Neighborhood Mixed Use
→ Zone 1
→ Zone 1 Regulations
→ Approximate Area
→ Transit-Proximity Dependency
→ Height Branch
→ Floor-Depth Rules
→ Partial Envelope

Key Findings:

- redevelopment-plan analysis requires internal-zone resolution;
- irregular geometry may prevent exact threshold selection;
- transit proximity can change the applicable height branch;
- deep-lot provisions may require interpretation;
- ground-floor and upper-floor envelopes may differ;
- parcel area, spatial eligibility, and site context must be resolved separately.


### Branch C — Redevelopment Plan + Map-Dependent Parcel Workflow

Validated by:
Case C — 2859 Kennedy Boulevard

Workflow:

Exact Address
→ Parcel
→ Journal Square 2060 Redevelopment Plan
→ Zone 3 Commercial Center
→ Zone-Specific Rules
→ Lot-Area Height Category
→ Floor-Specific Stepbacks
→ Parking Rule
→ Sidewalk Map Dependency
→ Site-Context Gap
→ Partial Envelope

Key Findings:

- exact parcel-level redevelopment analysis may depend on several regulatory maps;
- height can be selected deterministically once area is resolved;
- parking status may be determined by parcel width;
- different stories may require different floor plates;
- a site photograph can support context but cannot replace dimensional evidence;
- unresolved sidewalk conditions should stop the final footprint calculation.

## 8. Phase 1 Conclusion

The three validation cases demonstrate that the NUIC Zoning Feasibility Agent
should not be designed as a single PDF question-answering chatbot.

The manual workflow requires the following capability groups:

1. Property Resolution
   - Address Resolver
   - Parcel Resolver
   - Parcel Validator

2. Spatial and Regulatory Resolution
   - Zoning Framework Resolver
   - Internal Zone Resolver
   - Spatial Rule Resolver

3. Document Intelligence
   - Document Resolver
   - Version Checker
   - Regulation Retriever

4. Rule Application
   - Conditional Rule Analyzer
   - Rules Engine
   - Gap Detector

5. Quantitative Analysis
   - Parcel Geometry Calculator
   - Deterministic Calculator
   - Envelope Calculator

6. Reporting and Trust
   - Feasibility Reasoner
   - Evidence Packager
   - Confidence Evaluator
   - Human Review Gate

The MVP should support partial results.

A reliable output may contain:

- confirmed parcel information;
- confirmed zoning framework;
- confirmed applicable zone;
- structured regulations;
- completed deterministic calculations;
- unresolved site-specific conditions;
- explicit missing-data requirements;
- confidence levels.

A partial but evidence-backed result is preferable to a complete
but unsupported development estimate.

## 9. Quick Reference

This consolidated table preserves the former standalone workflow-table
overview. The detailed inputs, outputs, risks, stop conditions, and validation
cases remain in the preceding sections.

| Step | Human action | Primary output | Main risk or judgment point | Future tool |
| ---: | --- | --- | --- | --- |
| 1 | Resolve the address | Normalized location | Nearby or mismatched result | Address Resolver |
| 2 | Select the parcel | Address, block, lot, description | Wrong parcel | Parcel Resolver |
| 3 | Cross-check parcel identity | Verified address/block/lot | Conflicting records | Parcel Validator |
| 4 | Evaluate parcel geometry | Geometry status and dimensions | False rectangular assumptions | Parcel Geometry Resolver |
| 5 | Identify regulatory framework | Base zoning or redevelopment plan | Wrong framework | Zoning Framework Resolver |
| 6 | Identify internal plan zone | Internal district and zone | Plan mistaken for final zone | Internal Zone Resolver |
| 7 | Locate governing document | Controlling document | Wrong document | Document Resolver |
| 8 | Verify current version | Applicable version | Outdated regulation | Version Checker |
| 9 | Identify sections and maps | Scoped provisions and dependencies | Missing general provisions | Document Resolver |
| 10 | Extract use regulations | Structured use rules | Location-specific exceptions | Regulation Retriever |
| 11 | Extract dimensional rules | Structured dimensional rules | Conditional branches | Regulation Retriever |
| 12 | Extract parking rules | Parking status | Confusing minimum, maximum, and access rules | Parking Rule Resolver |
| 13 | Identify dependencies | Required input list | Applying unresolved rules | Conditional Rule Analyzer |
| 14 | Resolve spatial conditions | Spatial eligibility findings | Manual map-match uncertainty | Spatial Rule Resolver |
| 15 | Resolve site context | Verified physical inputs | Photos treated as dimensions | Site Context Resolver |
| 16 | Select rule branch | Applicable regulatory branch | Wrong threshold | Rules Engine |
| 17 | Calculate parcel metrics | Area and geometric values | False precision | Geometry Calculator |
| 18 | Perform zoning calculations | Setbacks, coverage, height, parking | Approximate inputs treated as exact | Deterministic Calculator |
| 19 | Construct floor envelope | Full or partial envelope | Floor-specific rules overlooked | Envelope Calculator |
| 20 | Identify constraints and opportunities | Feasibility findings | Conditional opportunity presented as confirmed | Feasibility Reasoner |
| 21 | Detect missing information | Open items and stop conditions | Continuing without required inputs | Gap Detector |
| 22 | Build evidence chain | Evidence-backed result package | Unsupported conclusions | Evidence Packager |
| 23 | Assign confidence | Confidence assessment | Confidence inconsistent with evidence | Confidence Evaluator |
| 24 | Conduct human review | Approved preliminary assessment | Automated output treated as final | Human Review Gate |

The three Phase 1 comparison cases remain distinct: Case A validates base
zoning with limited geometry dependencies; Case B validates an irregular
Jackson Hill parcel with transit and conditional-height dependencies; Case C
validates Journal Square Zone 3 with floor-specific, parking, sidewalk, and
site-context dependencies. In every branch, unresolved facts stop only the
dependent conclusion rather than suppressing other supported findings.

