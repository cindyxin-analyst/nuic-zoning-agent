# NUIC Zoning Feasibility Agent

An internal AI-assisted tool for preliminary zoning and development feasibility analysis for properties in Jersey City, New Jersey.

## Project Goal

Given a single Jersey City property address, the system aims to:

1. Identify the relevant parcel.
2. Determine the applicable zoning framework.
3. Locate authoritative zoning or redevelopment documents.
4. Extract relevant development standards.
5. Estimate a preliminary development envelope.
6. Identify key constraints and opportunities.
7. Provide source evidence and confidence levels.

## MVP Scope

### Input

- One Jersey City property address

### Output

- Parcel information
- Applicable zoning framework
- Development standards
- Preliminary development envelope
- Constraints and opportunities
- Source evidence
- Confidence level

## Out of Scope for MVP

The first MVP does not include:

- Rental comparable analysis
- MLS analysis
- StreetEasy analysis
- Construction cost estimation
- NOI calculation
- Cap rate valuation
- Debt/equity structure
- IRR calculation
- Investor presentation generation
- Architectural design generation

## Current Project Phase

### Phase 0 — Product Scope Definition

Current work includes:

- Defining the MVP scope
- Establishing product boundaries
- Defining expected inputs and outputs
- Preparing for manual workflow validation

See:

`docs/product_scope.md`

## Planned Workflow

```text
Address
   ↓
Parcel Identification
   ↓
Zoning Framework Identification
   ↓
Source Document Resolution
   ↓
Regulation Extraction
   ↓
Development Envelope Calculation
   ↓
Evidence-Backed Feasibility Report