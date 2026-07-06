# NUIC Zoning Feasibility Agent — Product Scope

## 1. Product

**Product Name:** NUIC Zoning Feasibility Agent

**Organization:** NUIC Development

**Product Type:** Internal AI-assisted real estate development feasibility tool

**Initial Geographic Scope:** Jersey City, New Jersey

---

## 2. Product Goal

Given a single Jersey City property address, the NUIC Zoning Feasibility Agent will identify the relevant parcel, determine the applicable zoning framework, interpret relevant zoning regulations, and generate a preliminary development feasibility assessment.

The purpose of the MVP is to support NUIC Development's early-stage acquisition and development screening workflow by reducing the time required to locate parcel information, identify governing zoning documents, extract development standards, and perform an initial development potential assessment.

The Agent is intended to support preliminary analysis and decision-making. It does not replace professional legal, zoning, planning, engineering, architectural, appraisal, or financial advice.

---

## 3. Core User

### Primary User

NUIC Development team members performing:

* Property acquisition screening
* Early-stage zoning research
* Development feasibility analysis
* Preliminary underwriting research
* Site opportunity assessment

---

## 4. MVP Input

The MVP accepts:

**One property address located in Jersey City, New Jersey.**

Example:

`[Jersey City Property Address]`

The first version of the Agent will process one property at a time.

Portfolio-level batch analysis is not included in the MVP.

---

## 5. MVP Workflow

The MVP should follow the following high-level workflow:

**Property Address**

↓

**Address Resolution**

Identify and confirm the property location.

↓

**Parcel Identification**

Identify relevant parcel information, including Block, Lot, parcel dimensions, lot area, and other available property information.

↓

**Zoning Framework Identification**

Determine whether the property is governed by:

* Base zoning district regulations;
* A redevelopment plan;
* An overlay or additional zoning condition;
* Multiple potentially relevant regulatory frameworks.

↓

**Source Document Resolution**

Locate the relevant zoning ordinance, redevelopment plan, map, schedule, or other authoritative planning document.

↓

**Regulation Extraction and Interpretation**

Identify development standards relevant to preliminary feasibility, including, where available:

* Permitted uses
* Conditional or prohibited uses
* Maximum building height
* Maximum number of stories
* Building coverage
* Lot coverage
* Floor area ratio, when applicable
* Front, side, and rear setbacks
* Density or unit limitations
* Parking requirements
* Ground-floor requirements
* Other development-specific restrictions or opportunities

↓

**Preliminary Development Envelope Calculation**

Combine parcel characteristics and applicable development standards to estimate preliminary development potential.

↓

**Evidence-Backed Feasibility Report**

Generate a structured report with zoning conclusions, calculations, source evidence, assumptions, constraints, opportunities, and confidence levels.

---

## 6. MVP Output

For each analyzed address, the Agent should generate the following sections.

### 6.1 Parcel Information

Where available:

* Property address
* Block
* Lot
* Parcel area
* Parcel dimensions
* Number of parcels involved
* Other relevant parcel characteristics

### 6.2 Applicable Zoning Framework

Identify:

* Base zoning district
* Redevelopment plan, when applicable
* Overlay or special condition, when applicable
* Governing document or documents
* Potential conflicts or uncertainties between regulatory sources

### 6.3 Development Standards

Extract and summarize relevant regulations, including:

* Permitted uses
* Maximum stories
* Maximum height
* Building coverage
* Lot coverage
* FAR, when applicable
* Setbacks
* Density requirements
* Parking requirements
* Other relevant development regulations

### 6.4 Preliminary Development Envelope

Where supported by available information, estimate:

* Lot area
* Maximum preliminary building footprint
* Potential number of stories
* Approximate gross development area
* Other basic development capacity indicators supported by the applicable regulations

All calculations must clearly state the formula, inputs, assumptions, and source rules used.

### 6.5 Constraints and Opportunities

Identify preliminary issues such as:

**Potential Constraints**

* Restrictive height limits
* Parking requirements
* Setback requirements
* Coverage limitations
* Irregular parcel geometry
* Multiple-parcel complexity
* Historic or overlay considerations
* Ambiguous or conflicting regulations
* Additional approvals that may be required

**Potential Opportunities**

* Higher permitted density
* Favorable building coverage
* Mixed-use permissions
* Redevelopment incentives
* Reduced parking requirements
* Parcel assemblage potential
* Other regulatory advantages

### 6.6 Source Evidence

Every material zoning conclusion should be linked to supporting source evidence.

Where possible, the report should identify:

* Source document name
* Relevant section
* Relevant page number
* Relevant table or schedule
* Source URL or document reference

The Agent should distinguish between:

1. Source facts
2. Calculations
3. Assumptions
4. Interpretations

### 6.7 Confidence Level

Each major conclusion should include a confidence assessment.

Suggested levels:

**High Confidence**

The applicable zoning framework and rule are clearly identified in authoritative sources.

**Medium Confidence**

The conclusion is supported by available evidence but requires additional verification or interpretation.

**Low Confidence**

The governing framework, source information, property condition, or regulatory interpretation is unclear or incomplete.

The Agent must clearly flag uncertain conclusions rather than presenting assumptions as facts.

---

## 7. OUT OF SCOPE FOR MVP

The following functions are explicitly outside the scope of the first MVP:

* Rental comparable analysis
* MLS analysis
* StreetEasy analysis
* Construction cost estimation
* NOI calculation
* Cap rate valuation
* Debt/equity structure
* IRR calculation
* Investor presentation generation
* Architectural design generation

These capabilities may be considered in future agents or later modules but are not part of the NUIC Zoning Feasibility Agent MVP.

---

## 8. Important Product Boundaries

The Agent provides a **preliminary zoning and development feasibility assessment**.

The Agent does not:

* Guarantee municipal approval;
* Provide a legal zoning opinion;
* Replace confirmation with Jersey City planning or zoning officials;
* Produce architectural drawings;
* Produce final construction area calculations;
* Produce a complete financial underwriting model;
* Recommend an investment decision without human review.

Human review is required before using the Agent's output for acquisition, design, financing, entitlement, construction, or investment decisions.

---

## 9. MVP Success Criteria

The MVP will be considered successful when it can take a single Jersey City address and consistently:

1. Identify the correct parcel or clearly flag parcel uncertainty.
2. Identify the applicable zoning district or redevelopment plan.
3. Locate the relevant governing document.
4. Extract key development standards with source evidence.
5. Perform transparent preliminary development-envelope calculations.
6. Identify important constraints, opportunities, and unresolved questions.
7. Provide confidence levels for material conclusions.
8. Clearly distinguish facts, calculations, assumptions, and interpretations.
9. Produce results in a repeatable report structure.

The MVP should first be validated against manually researched Jersey City properties before expanding to additional functionality.

---

## 10. Future Expansion Possibilities

Possible future agents or modules may include:

* Rental Market Analysis Agent
* Acquisition Underwriting Agent
* Construction Cost Analysis Agent
* Investment Return Analysis Agent
* Investor Presentation Agent
* Project Monitoring Agent

These future modules should consume structured outputs from the Zoning Feasibility Agent rather than being included in the initial MVP.
