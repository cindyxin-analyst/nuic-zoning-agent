# Evidence Engine Production Hardening Audit

## 1. Executive Summary

This increment connects the Evidence and Buildable Concept adapters to the
existing `/api/v1/property-question` production call path without changing its
public schema. `What can I build here?` uses the full internal path when
`NUIC_ENABLE_BUILDABLE_CONCEPT_V1=1`; with the flag off, the legacy path is
unchanged. Shadow, production OCR, source-drift gate, golden-evaluation gate and
practical-concept behavior remain independently disabled by default.

The implementation reuses the existing document registry/resolver, PDF and
Municode providers, Phase 11 validation, Phase 8/9 calculations, Phase 16
geospatial output, DevelopmentAnalysis and development options. No parallel
registry, resolver, public endpoint or public calculation engine was created.

Final results:

- Offline: `1028 passed, 28 skipped`.
- Live official endpoints: `1054 passed, 2 skipped`.
- The two remaining skips are missing, human-reviewed official PDF fixtures.

## 2. Files Changed

### Added

- `src/evidence_concept_integration.py`
- `src/evidence_shadow.py`
- `src/evidence_integrity.py`
- `src/official_fixture_loader.py`
- `src/ocr_provider.py`
- `src/source_drift.py`
- `src/buildable_concept_layers.py`
- `src/feature_flags.py`
- `scripts/benchmark_evidence_hardening.py`
- `scripts/run_golden_evaluation.py`
- `tests/fixtures/official_documents/manifest.json`
- `tests/fixtures/gold_annotations/README.md`
- `tests/golden_cases/templates.json`
- `tests/snapshots/property_question_contract_v1.json`
- P0/P1/P2 test modules named in the test-results section.

### Modified

- `src/unified_property_question.py`
- `src/evidence_validation.py`
- `src/source_policy.py`
- `src/evaluation.py`
- `src/buildable_calculations.py`
- `src/preliminary_buildable_concept.py`

### Deleted

- None.

### Intentionally unchanged

- `data/zoning_registry.json`
- `src/document_resolver.py`
- `src/property_question_api.py` endpoint path and response model
- PropertyRecord, ZoningRecord, ZoningRules and ValidationResult
- verified_assertions and confidence/report adapters
- existing Streamlit response consumers
- Phase 8/9/16 calculation and geospatial implementations

## 3. Endpoint Integration Trace

With `NUIC_ENABLE_BUILDABLE_CONCEPT_V1=1`, a development-analysis request
executes:

```text
/api/v1/property-question
  -> answer_unified_property_question
  -> existing property + regulatory route resolution
  -> existing generate_development_analysis
  -> adapt existing DevelopmentSource graph to SourceDocument v1
  -> plan_question
  -> retrieve_evidence_bundle
  -> EvidenceSlotResult coverage matrix
  -> targeted second pass when required
  -> existing validated claim/source graph gate
  -> Phase 11 validation-used assertion
  -> Phase 8/9/16 result consumption
  -> DeliverabilityGate
  -> unchanged PropertyQuestionResponse
```

Observed internal audit from the integration test:

```json
{
  "engine_version": "evidence-concept-v1",
  "question_plan_used": true,
  "source_document_ingestion_used": true,
  "evidence_matrix_created": true,
  "second_pass_triggered": true,
  "claim_validator_used": true,
  "phase_11_validation_used": true,
  "deliverability_gate_used": true,
  "legacy_answer_path_used": false,
  "error": null
}
```

The audit is request-local and absent from public serialization and OpenAPI.

## 4. Official Fixture Status

The fixture framework declares:

- `jackson_hill_native`: expected local file
  `tests/fixtures/official_documents/jackson_hill_redevelopment_plan.pdf`,
  including reviewed page 12 annotations.
- `jackson_avenue_scanned`: expected local file
  `tests/fixtures/official_documents/jackson_avenue_redevelopment_plan.pdf`,
  including reviewed page 4 annotations.

Neither PDF is committed. Tests skip with the precise required path. No
generated PDF is described as an official fixture, and no excerpt/value was
invented. Once supplied, a present PDF requires nonempty, human-reviewed gold
annotations and may optionally enforce its SHA-256 checksum.

## 5. OCR Architecture

`OcrProvider` is vendor-neutral and exposes page extraction with language hints.
Implementations:

- `DisabledOcrProvider`
- `TestOcrProvider`
- lazy-loaded `LocalTesseractOcrProvider`
- callable-based `ExternalOcrProviderAdapter`

The pipeline has explicit orientation/deskew/denoise/contrast preprocessing
boundaries. Missing optional dependencies return `dependency_unavailable`
instead of crashing the endpoint.

Defaults:

- critical threshold: `0.92`
- general threshold: `0.75`
- OCR disabled
- preprocessing disabled
- numeric second-read disabled

Full-page and cropped numeric results are compared. Tested disagreements
`15/45`, `3/8`, `0.5/5`, `50%/80%`, `25/2.5 ft` and section identifiers all
produce `requires_human_review`.

## 6. Authority Policy

Authority resolution checks legal relationship and applicability rather than
selecting the latest date. It handles:

- base ordinance and redevelopment plans
- adopted and definition-only amendments
- consolidated plans
- proposed or repealed documents
- explicit supersession
- topic scope
- zone, subdistrict and block/lot scope
- currency verification
- duplicate application of consolidated amendments

Proposed, repealed, superseded, wrong-scope and wrong-location sources cannot
control. Unknown currentness requires review. Unrelated newer amendments do not
override bulk rules. Unrelated same-rank adopted sources return
`conflicting_sources`.

## 7. Snapshot Compatibility

The snapshot freezes:

- endpoint path
- request and response fields/types
- response-type enum
- serialization-visible DevelopmentSource fields
- public Supporting Sources behavior

`official_url`, internal retrieval URL, engine audit and shadow differences do
not appear in public serialization. Feature flags default off. The OpenAPI
schema contains no internal audit type.

## 8. Shadow Mode Comparison

`NUIC_ENABLE_EVIDENCE_SHADOW_MODE=1` keeps the legacy response user-visible and
runs the new comparison synchronously within the same request. It has no queue
or asynchronous dependency.

Example error-isolation result:

```json
{
  "legacy_status": "partially_answered",
  "new_status": "error",
  "topic_differences": [],
  "value_differences": [],
  "unit_differences": [],
  "condition_differences": [],
  "citation_differences": [],
  "missing_slot_differences": [],
  "confidence_differences": [],
  "source_conflicts": [],
  "cross_zone_contamination_detected": false,
  "new_engine_error": "RuntimeError: new engine failed"
}
```

The exception does not escape and the difference is not public.

## 9. Mutation Test Results

All tested mutations were rejected:

| Mutation | Rejection |
|---|---|
| Wrong zone | `wrong_zone` |
| Wrong controlling document | `wrong_controlling_document` |
| Removed condition | `condition_not_preserved` |
| Changed 45 to 85 | `numeric_value_not_in_excerpt` |
| Removed citation | `citation_required` |
| Low-confidence OCR number | `low_ocr_confidence` |
| Removed table column | `table_mapping_incomplete` |
| Superseded document | `superseded_document` |

Citation excerpts additionally require a matching source-text SHA-256 and exact
substring offsets. Tampering produces `EXCERPT_INTEGRITY_FAILURE`.

## 10. Golden Evaluation Metrics

Actual runner output:

```json
{
  "reviewed_case_count": 0,
  "draft_case_count": 1,
  "metrics": null,
  "threshold_evaluation_status": "Insufficient human-reviewed gold cases for production threshold evaluation.",
  "case_results": []
}
```

Draft cases never contribute to production accuracy.

## 11. Performance

Deterministic local adapter benchmark, mean milliseconds:

| Case | ms |
|---|---:|
| Cold checksum cache | 0.0010 |
| Warm checksum cache | 0.0005 |
| OCR provider adapter (test provider, no real OCR compute) | 0.0109 |
| Second-pass evidence bundle | 0.5208 |
| Ordinary parking question plan | 0.0397 |
| What-can-I-build question plan | 0.1334 |

These are orchestration costs, not network/PDF rendering/Tesseract latency.
The final live test suite completed in 128.96 seconds.

## 12. Concept, Provenance and Deliverability

The system now distinguishes:

1. Regulatory Envelope: verified rules, conditions and citations.
2. Geometry Envelope: Phase 16 verified geometry and deterministic outputs.
3. Practical Concept: circulation/core/MEP/layout assumptions, always
   `preliminary_only=true` and `architect_review_required=true`.

Unverified Phase 16 geometry cannot populate GeometryEnvelope. Option A/B
provenance rejects unverified bonuses and variance bases; Option C may contain
them with conditions and review paths. A stale, missing, unresolved,
conflicting, low-confidence or human-review-only calculation input removes the
numeric output and sets `reproducible=false`.

The enhanced gate structurally sets:

- preliminary conclusion level
- no legal reliance
- municipal confirmation required
- rule/geometry/currency/calculation states
- conflicts, missing items and required reviews
- permitted conclusion language

## 13. Correction Approval Workflow

States:

```text
submitted -> triaged -> evidence_checked -> approved -> published -> rolled_back
```

Rejection is allowed from review states. Publication requires verified official
source, document and locator, zone/subdistrict, currentness, reviewer, before/
after diff, reason, affected findings, rerun golden cases, approval timestamp
and rollback reference. The store is append-only; rollback makes the latest
record non-production without erasing history.

## 14. Remaining Human Review Requirements

- Obtain and review official Jackson Hill and Jackson Avenue PDFs.
- Add exact page/printed-page/section/table/row/column gold annotations.
- Confirm adoption/currentness and amendment relationships.
- Approve zone/subdistrict/block-lot crosswalks.
- Review low-confidence OCR and map interpretation.
- Verify surveys and parcel/frontage geometry.
- Architect/planner review of practical concepts.
- Structural/MEP review.
- Municipal zoning/permit confirmation.

## 15. Test Commands and Actual Results

P0-A:

```text
python -m pytest tests/test_evidence_engine_integration.py -q ...
3 passed
full: 977 passed, 26 skipped
```

P0-B:

```text
1 passed, 2 skipped
full: 978 passed, 28 skipped
```

P0-C:

```text
8 passed
full: 986 passed, 28 skipped
```

P0-D:

```text
11 passed
full: 997 passed, 28 skipped
```

P0-E:

```text
4 passed
full: 1001 passed, 28 skipped
```

P1:

```text
17 passed
full: 1018 passed, 28 skipped
```

P2:

```text
9 passed
full at the end of P2: 1027 passed, 28 skipped
```

Final targeted hardening:

```text
45 passed, 2 skipped
```

Final offline:

```powershell
python -m pytest -q --basetemp .pytest-evidence-hardening -p no:cacheprovider
# 1028 passed, 28 skipped in 22.39s
```

Final live:

```powershell
$env:RUN_LIVE_NETWORK_TESTS="1"
python -m pytest -q --basetemp .pytest-evidence-hardening-live -p no:cacheprovider
# 1054 passed, 2 skipped in 128.96s
```

## 16. Feature Flags and Rollback

All default to `0`:

```text
NUIC_ENABLE_BUILDABLE_CONCEPT_V1
NUIC_ENABLE_EVIDENCE_SHADOW_MODE
NUIC_ENABLE_PRODUCTION_OCR
NUIC_ENABLE_SOURCE_DRIFT_CHECK
NUIC_ENABLE_GOLDEN_EVALUATION_GATE
NUIC_ENABLE_PRACTICAL_CONCEPT_LAYER
```

Progressive rollout:

1. Enable shadow mode only.
2. Review internal differences and source drift.
3. Populate reviewed official fixtures/golden cases.
4. Enable the golden gate.
5. Enable buildable-concept v1 for controlled traffic.
6. Enable production OCR/practical layer only after dependencies and reviews.

Rollback requires setting the flags back to `0`; the unchanged legacy endpoint
path and schemas remain available. Published corrections use their recorded
rollback references and append a `rolled_back` state rather than deleting
history.
