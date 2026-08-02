# Phase 12 Real-Case Audit

## Audit boundary

This audit uses repository-local fixtures and artifacts only. It makes no live network or LLM calls and does not modify source artifacts. Confidence measures evidence completeness and traceability, not approval probability. Numeric scores below are internal audit values only; user output contains High/Medium/Low plus Scope.

The local case index comes from `data/zoning_test_cases.json` and `data/test_cases.json`. The audited Phase 10-shaped inputs are conservatively adapted from:

- `data/demo_outputs/285_liberty.json`
- `data/demo_outputs/127_129_warner.json`
- `data/demo_outputs/2859_kennedy.json`

Jackson Hill was additionally compared with the existing `evidence/case_B/phase6` and `evidence/case_B/phase7` structured artifacts to classify its missing assertion flow.

| Case | Envelope confidence | Full feasibility confidence | Main limitation |
| --- | --- | --- | --- |
| R-1, Block 3304 Lot 46 | Low — Development envelope | Low — Full zoning feasibility | No field-specific assertions or accepted regulatory date in the local Phase 10 artifact |
| Jackson Hill, Block 27001 Lot 9 | Low — Development envelope | Low — Full zoning feasibility | Use assertion propagation is fixed; height, coverage, and regulatory date remain unresolved |
| Journal Square, Block 10601 Lot 48 | Low — Development envelope | Low — Full zoning feasibility | Coverage and structured use/parking assertions are absent; regulatory date remains unverified |

## R-1 base zoning

- Address: 285 Liberty Ave, Jersey City, NJ
- Verified assertions: `permitted_uses` from `jackson_hill_rdp:0009`, page 10
- Assertion coverage: `permitted_uses=complete`, `max_stories=incomplete`, `max_lot_coverage_pct=incomplete`
- Controlling height fields: `max_stories`
- Component breakdown: parcel 20, zoning 20, use 10, remaining regulatory evidence/document components 0
- Internal audit raw score: 50
- Caps: Phase 11 blocking failure, validation-only report, critical evidence/assertion coverage incomplete
- Envelope user view: Low — Development envelope
- Full-feasibility user view: Low — Full zoning feasibility
- Classification: genuine data gap. The local artifact contains narrative source notes but no confidence-eligible field-specific assertions.

## Jackson Hill redevelopment

- Address: 127-129 Warner Ave, Jersey City, NJ; Block 27001 Lot 9
- Verified assertions: none
- Assertion coverage: `max_stories=incomplete`, `max_lot_coverage_pct=incomplete`
- Controlling height fields: `max_stories`
- Component breakdown: parcel 20, zoning 20, all regulatory evidence/document components 0
- Internal audit raw score: 40
- Caps: Phase 11 blocking failure and validation-only report; Full profile also records missing verified use
- Envelope user view: Low — Development envelope
- Full-feasibility user view: Low — Full zoning feasibility
- Classification: adapter gap fixed. The Phase 7 structured `found` use values and their official citation are deterministically preserved as a Phase 10 assertion and accepted by Phase 11.

No synthetic assertion was added. Height, coverage, and the regulatory date remain unresolved, so both profiles correctly remain Low.

## Journal Square redevelopment

- Address: 2859 Kennedy Blvd, Jersey City, NJ; Block 10601 Lot 48
- Verified assertions: none
- Assertion coverage: `max_stories=incomplete`, `max_lot_coverage_pct=incomplete`
- Controlling height fields: `max_stories`
- Component breakdown: parcel 20, zoning 20, all regulatory evidence/document components 0
- Internal audit raw score: 40
- Caps: Phase 11 blocking failure, validation-only report, critical evidence/assertion coverage incomplete
- Envelope user view: Low — Development envelope
- Full-feasibility user view: Low — Full zoning feasibility
- Classification: genuine structured-data gap. The local artifact describes height, uses, and a parking restriction narratively, but contains no Phase 11-verifiable assertion objects. Coverage is explicitly unresolved.

## Reproduction

```powershell
python -m scripts.audit_confidence_real_cases
python -m pytest tests/test_phase12_real_case_audit.py -q
```
