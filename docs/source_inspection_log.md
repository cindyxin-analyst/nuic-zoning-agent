# Phase 0 Source Inspection

## Project Scope Confirmation

### Project Name

NUIC Zoning Feasibility Agent

### Primary Business Goal

Build an AI-assisted zoning feasibility tool that can take a Jersey City property address and return a preliminary development feasibility analysis.

The first agent focuses on answering:

* What zoning framework applies to this property?
* Is the property in a base zoning district or a redevelopment plan area?
* What can potentially be built on this site?
* What key zoning rules should be reviewed before deeper underwriting?

### Confirmed MVP Scope

The MVP focuses on the zoning and feasibility portion of the underwriting workflow.

Included in MVP:

* Address-based property lookup
* Parcel identification
* Base zoning identification
* Redevelopment plan identification
* Historic district detection
* Overlay layer detection
* Preliminary zoning context summary
* Source-backed output for future zoning rule analysis

Excluded from MVP:

* Full financial underwriting
* Rent comparable analysis
* MLS / StreetEasy analysis
* Construction cost modeling
* NOI / cap rate valuation
* Investor deck generation
* Architectural design generation
* Final legal or zoning determination

### Confirmed Workflow

Expected Agent 1 workflow:

1. User enters a Jersey City property address.
2. System resolves the address to parcel information.
3. System retrieves block, lot, and parcel-level information.
4. System checks applicable base zoning.
5. System checks applicable redevelopment plan district.
6. System checks historic district status.
7. System checks applicable overlay layers.
8. System generates a preliminary zoning feasibility summary.

### Key Design Decision

The first agent should not attempt to complete the entire real estate underwriting process.

Instead, the first agent should focus on the zoning feasibility foundation:

Address
→ Parcel
→ Zoning Context
→ Applicable Rules
→ Preliminary Buildability Assessment

### Notes

The project should be treated as a phased development project.

Phase 0 confirms that the first usable product should be a zoning feasibility agent, not a full underwriting or investor presentation agent.

The output should always be described as preliminary and should not replace review by an architect, zoning officer, attorney, or other qualified professional.

# Phase 1 Source Inspection

## Manual Workflow and Business Logic Validation

### Business Process Reviewed

The manual NUIC workflow for evaluating a potential property acquisition was reviewed and converted into an initial technical workflow.

Current manual process:

1. Receive a property address.
2. Search the property on the Jersey City zoning map.
3. Identify the parcel.
4. Determine whether the site is under base zoning or a redevelopment plan.
5. Open the applicable zoning or redevelopment document.
6. Review development rules manually.
7. Estimate development potential based on lot size, height, stories, coverage, and use restrictions.
8. Use this zoning feasibility information as the first step before financial underwriting.

### Confirmed Business Logic

Property value and development potential are strongly affected by zoning characteristics such as:

* Base zoning district
* Redevelopment plan district
* Maximum number of stories
* Maximum height
* Permitted uses
* Lot coverage
* Lot size thresholds
* Parking requirements
* Proximity to transit
* Whether multiple parcels can be combined

### Key Feasibility Question

The first agent should help answer:

Can this property support a valuable development opportunity based on zoning and parcel characteristics?

More specifically:

* What zoning district or redevelopment plan applies?
* What type of building may be allowed?
* How many floors may be possible?
* Is multifamily or mixed-use development potentially allowed?
* Are there special constraints that need human review?

### Validated Example Use Case

Example workflow discussed:

A property located in a redevelopment plan area requires the user to:

1. Locate the property on the zoning map.
2. Identify the redevelopment plan.
3. Open the redevelopment plan document.
4. Match the site to the correct internal zone or subdistrict.
5. Review lot-size-based development standards.
6. Estimate how many floors and how much building area may be possible.

### Agent Design Implication

The agent must not only retrieve a zoning label.

It must connect multiple pieces of information:

* Address
* Parcel
* Zoning district
* Redevelopment plan
* Internal district or subdistrict
* Lot size
* Applicable zoning rules
* Preliminary development calculation

### Notes

The first working demo should prioritize correctness and traceability over design polish.

The agent should include source evidence whenever possible so NUIC can verify why a zoning conclusion was produced.

Phase 1 confirms that the agent should behave like a workflow assistant for early acquisition screening, not a generic chatbot.

# Phase 2 Source Inspection

## Open Data and Parcel Source Review

### Jersey City Parcel Data

Source Type:
Jersey City Open Data API

Purpose:
Used to identify parcel-level information for a given property, including block and lot information.

Primary Use in Agent:
Address / parcel lookup and validation.

Key Fields Observed:

* Address Number
* Street Name
* Block
* Lot
* Qualifier
* X_UID
* PAMS_PIN
* Unique ID
* Shape / geometry-related fields
* Lot area fields where available

### Validated Case C

Property:
2859 Kennedy Blvd, Jersey City, NJ

Expected Parcel:

* Block: 10601
* Lot: 48

Observed API Result:

* Total records returned: 1
* Address Number: 2859
* Street Name: KENNEDY BLVD.
* Block: 10601
* Lot: 48
* X_UID: 0906_10601_48
* PAMS_PIN: 0906_10601_48

### Parcel Query Logic

The parcel API can be queried using block and lot filters.

Example query logic:

```text
block = "10601" AND lot = "48"
```

This confirms that parcel-level validation can be performed programmatically after the property is resolved to a block and lot.

### Source Role in the Agent

The parcel source should support:

1. Confirming the correct property record.
2. Retrieving block and lot identifiers.
3. Supporting downstream GIS layer intersection.
4. Providing parcel metadata for the zoning feasibility report.

### Limitation

Parcel lookup alone does not determine what can be built.

Parcel data must be combined with:

* Base zoning layer
* Redevelopment plan layer
* Historic district layer
* Overlay layers
* Applicable zoning or redevelopment documents

### Notes

Phase 2 confirms that parcel-level source data can be accessed and validated through structured data.

The parcel source should be treated as a foundational data source, but not the only source of zoning truth.

The next technical requirement is connecting parcel data to GIS zoning layers through geometry, coordinates, or block / lot matching.

# Phase 3 Source Inspection

## Pipeline and Validation Source Review

### Pipeline Goal

Phase 3 focused on designing and validating the first technical pipeline for the zoning feasibility agent.

Target pipeline:

Address / Test Case
→ Parcel Data
→ GIS Zoning Layers
→ Zoning Context
→ Structured Output
→ Automated Test Validation

### Confirmed Project Files

Relevant files created or used during Phase 3:

```text
data/zoning_registry.json
data/zoning_test_cases.json
scripts/check_arcgis_layers.py
tests/test_zoning.py
```

### Zoning Registry

File:

```text
data/zoning_registry.json
```

Purpose:

Stores known zoning and redevelopment source configuration for the agent.

Expected role:

* Keep official layer URLs in one place.
* Map zoning source names to source metadata.
* Support future document lookup.
* Avoid hard-coding layer URLs directly inside agent logic.

### Zoning Test Cases

File:

```text
data/zoning_test_cases.json
```

Purpose:

Stores known validation cases for checking whether the pipeline returns expected zoning results.

Expected fields:

* Address
* Expected base zoning
* Expected redevelopment plan
* Expected redevelopment zone / internal district
* Expected notes
* Case type

### ArcGIS Layer Check Script

File:

```text
scripts/check_arcgis_layers.py
```

Purpose:

Validates whether target ArcGIS FeatureServer layers are reachable and whether expected fields are available.

Confirmed validation behavior:

* Connects to layer URL.
* Reads layer metadata.
* Confirms geometry type.
* Confirms object ID field.
* Confirms expected fields.
* Runs a simple query.
* Prints sample feature attributes.

### Validated Script Output

Validated Layer:

Base Zoning

Layer URL:

```text
https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Zoning_Districts/FeatureServer/0
```

Observed Metadata:

* Layer Name: ZONING DISTRICTS
* Geometry Type: esriGeometryPolygon
* Object ID Field: FID

Observed Fields:

* FID
* ZONE
* REPLAN
* SYMBOL
* NUMBER
* ACRE
* SQ_FEET
* NAME
* ADPT_DATE
* LINK
* Shape_Leng
* Shape_Area
* Shape__Area
* Shape__Length

Expected Fields Confirmed:

* ZONE
* REPLAN
* NAME
* LINK

### Automated Test Validation

Test Command:

```text
python -m pytest tests/test_zoning.py -q -s
```

Observed Result:

```text
3 passed
```

### Confirmed Test Meaning

The passing tests confirm that the current zoning pipeline can correctly validate at least the initial expected zoning cases.

Confirmed cases include:

* Base zoning case
* Redevelopment plan case
* More complex redevelopment / zoning case

### Source Role in the Agent

Phase 3 sources support the first reliable version of the technical pipeline.

The validated pipeline should eventually power the following agent behavior:

1. Read a test address or parcel.
2. Query GIS zoning layers.
3. Identify base zoning.
4. Identify redevelopment plan context.
5. Return structured zoning context.
6. Validate result against expected test cases.

### Notes

Phase 3 confirms that the project has moved from manual research into a working technical validation pipeline.

The successful test result is important because it shows that the zoning layer logic is not only theoretical but can be checked automatically.

Future Phase 3 improvements should include:

* More test cases
* Separate tests for base zoning, redevelopment plans, historic districts, and overlays
* Edge cases for parcels intersecting multiple layers
* Tests for missing or ambiguous zoning results
* Tests for source links and zoning document availability


# Phase 4 Source Inspection

## Confirmed GIS Layers

### Base Zoning

Layer URL:
https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Zoning_Districts/FeatureServer/0

Layer Name:
ZONING DISTRICTS

Geometry Type:
esriGeometryPolygon

Key Fields:
- ZONE
- REPLAN
- NAME
- LINK

Validated Case:
285 Liberty Ave, Jersey City, NJ

Observed Result:
- ZONE: R-1
- REPLAN: No

---

### Redevelopment Plans

Layer URL:
https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Redevelopment_Districts/FeatureServer/0

Layer Name:
Redevelopment_Districts

Geometry Type:
esriGeometryPolygon

Key Fields:
- RDP_NAME
- ZONES
- LINK

Validated Cases:

127-129 Warner Ave:
- RDP_NAME: Jackson Hill
- ZONES: Neighborhood Mixed Use

2859 Kennedy Blvd:
- RDP_NAME: Journal Square 2060
- ZONES: Zone 3 - Commercial Center

---

### Historic Districts

Layer URL:
https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Historic_Districts/FeatureServer/1

Key Field:
- Name

---

### Overlay Layers

Restaurant Overlay:
https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Interactive_Zoning_Map/FeatureServer/2

RiverView Arts District Overlay:
https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Interactive_Zoning_Map/FeatureServer/3

Palisade Preservation Overlay:
https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Interactive_Zoning_Map/FeatureServer/4

## Notes

Overlay names are inferred from matched layer names rather than attributes because these layers do not expose a consistent overlay name field.

Redevelopment plan internal district information is currently read from the `ZONES` field in the Redevelopment_Districts layer.

# Phase 5 — Zone to Document Registry

## Objective

Create a deterministic mapping from Phase 4 zoning results to the
official regulatory documents required for zoning analysis.

## Inputs

- redevelopment_plan
- base_zone
- overlays

## Outputs

- primary_document
- supplemental_documents
- amendments

## Precedence Rules

1. A redevelopment plan is primary when present.
2. Base zoning is primary only when no redevelopment plan applies.
3. Base zoning is not automatically applied to redevelopment areas.
4. Supplemental documents must be explicitly registered.
5. Overlay documents are added as supplemental documents.
6. Amendments must preserve adoption, effective-date, and
   incorporation status.

## Initial Registry Coverage

- R-1
- Jackson Hill Redevelopment Plan
- Journal Square 2060 Redevelopment Plan

## Known Open Items

- Verify effective dates.
- Verify amendment adoption status.
- Determine whether amendments are incorporated into the latest plan.
- Complete Journal Square 2060 amendment inventory.
- Add overlay bindings after Phase 4 overlay validation.

## Out of Scope

- PDF downloading
- PDF text extraction
- regulation parsing
- LLM retrieval
- development-envelope calculations

# Phase 7 Structured Zoning Output — Runbook

## Purpose

Phase 7 converts Phase 6 zoning evidence into a strictly typed,
evidence-grounded zoning answer and records enough metadata to reproduce,
review, and compare every production run.

## Production flow

```text
Phase 6 prompt and evidence bundle
    → EvidencePackage
    → OpenAI structured output
    → Pydantic validation
    → strict citation grounding
    → deterministic quality evaluation
    → approved-baseline regression comparison
    → production observability
    → immutable run archive
    → final offline acceptance
```

## Standard production command

```powershell
python -m scripts.run_phase7_pipeline `
    --address "127-129 Warner Ave, Jersey City, NJ" `
    --topics zonescope permitted_uses building_coverage `
    --model gpt-5-mini `
    --case-id case_B `
    --baseline baselines\case_B\phase7_approved_baseline.json
```

Expected nonblocking status for the current approved Case B workflow:

```text
Status: completed_with_review
Quality passed: True
Regression passed: True
Regressions: 0
```

`completed_with_review` is acceptable when the remaining conditions are
explicitly reviewed and documented.

## Final acceptance

First run without acknowledgment:

```powershell
python -m scripts.accept_phase7_run
```

Exit codes:

```text
0 = accepted
1 = blocking acceptance failure
2 = functional checks passed but review acknowledgment is required
```

Inspect the generated report:

```powershell
Get-Content `
    evidence\case_B\phase7\acceptance_report.json `
    -Raw |
    ConvertFrom-Json |
    ConvertTo-Json -Depth 30
```

After reviewing the listed quality warnings, regression review changes,
input-token usage, and latency:

```powershell
python -m scripts.accept_phase7_run `
    --acknowledge-review
```

## Required artifacts

```text
evidence/case_B/phase7/
├── evidence_package.json
├── structured_zoning_answer.json
├── quality_report.json
├── regression_report.json
├── pipeline_result.json
├── acceptance_report.json
└── runs/
    └── <run_id>/
        ├── evidence_package.json
        ├── structured_zoning_answer.json
        ├── quality_report.json
        ├── regression_report.json
        ├── pipeline_result.json
        └── acceptance_report.json
```

## Status meanings

### completed

The quality gate passed and no review-only condition remains.

### completed_with_review

The quality and regression gates passed, but one or more nonblocking
conditions require human review.

### quality_failed

Evidence grounding or deterministic answer-quality validation failed.

### regression_failed

The current result has a blocking semantic regression relative to the
approved baseline.

## Baseline policy

Do not overwrite an approved baseline merely to make a new run pass.

Baseline replacement is allowed only after:

1. strict grounding passes;
2. the quality gate passes;
3. blocking regressions are understood;
4. new zoning values and applicability qualifiers are manually checked;
5. citation changes are reviewed;
6. the replacement is committed separately.

## Failure diagnostics

A failed production invocation writes:

```text
evidence/case_B/phase7/latest_failure.json
evidence/case_B/phase7/runs/<run_id>/failure_report.json
```

The failure report must not contain the API key, complete prompt, or raw
model response.

## Performance interpretation

High token usage or latency does not automatically make the zoning answer
incorrect. Phase 7.10 records them as review warnings.

The current Case B run used roughly 30,000 input tokens and took roughly
33 seconds end to end. This is acceptable for functional Phase 7 completion,
but prompt reduction, retrieval compression, and prompt caching should be
considered in the next optimization phase.

## Test commands

```powershell
python -m pytest tests/test_phase7_acceptance.py -q
python -m pytest -q
```

Live ArcGIS integration tests remain separate from deterministic offline
tests and should be run only when network access is available.

# Phase 7 Completion Checklist

## Structured generation

- [x] Strict Pydantic structured-output schema
- [x] OpenAI Responses API integration
- [x] Requested-topic enforcement
- [x] Duplicate-citation normalization

## Evidence safety

- [x] Allowed chunk-ID validation
- [x] Document, section, and page metadata validation
- [x] Strict supporting-text grounding
- [x] PDF typography and line-hyphenation handling
- [x] No unsupported derived zoning calculations

## Quality and regression

- [x] Deterministic quality report
- [x] Approved semantic baseline
- [x] Blocking regression detection
- [x] Review-only text and citation change handling
- [x] Improvement reporting
- [x] No automatic baseline overwrite

## Production integration

- [x] Single integrated Phase 7 command
- [x] Atomic latest-artifact writes
- [x] Immutable per-run archive
- [x] OpenAI request and response IDs
- [x] Returned model snapshot
- [x] Token usage and latency
- [x] Prompt, evidence, and baseline fingerprints
- [x] Safe failure report

## Final acceptance

- [x] Latest artifact consistency check
- [x] Immutable archive consistency check
- [x] Baseline and evidence fingerprint verification
- [x] Observability completeness check
- [x] Token-accounting consistency check
- [x] Review acknowledgment workflow
- [x] Acceptance report archived with the run
- [x] Phase 7 runbook

## Completion rule

Phase 7 is complete when:

```text
pipeline status is completed or completed_with_review
quality passed is True
regression passed is True
regressions equal 0
final acceptance error_count equals 0
review conditions are acknowledged when present
```

## Deferred optimization work

The following are not Phase 7 correctness blockers and should be tracked
separately:

- reduce the 120k-character authoritative prompt;
- reduce input-token usage;
- improve cached-input-token utilization;
- reduce end-to-end model latency;
- expand approved baselines beyond Case B;
- confirm property-specific applicability before applying conditional rules
  such as standards limited to through lots.