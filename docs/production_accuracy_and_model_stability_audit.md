# Production Accuracy and Model Stability Audit

## 1. Executive Summary

Production hardening implementation complete for the scoped Golden Case state
machine, production gate, UI smoke/E2E harness, deterministic model-output
comparison, fallback validation utilities, and remote PDF/OCR security policy.

Production accuracy validation complete: **No**. There are zero eligible
human-reviewed Golden Cases and two required official PDF fixtures are absent.
The production Buildable Concept gate therefore remains fail-closed.

## 2. Files Added/Modified/Deleted

Added: `src/golden_validation.py`, `src/golden_gate.py`,
`src/model_stability.py`, `src/remote_document_security.py`,
`scripts/register_official_fixture.py`, the production-validation tests, and
this audit. Modified: `src/feature_flags.py`,
`src/unified_property_question.py`, `src/official_fixture_loader.py`,
`src/remote_pdf_document_provider.py`, `scripts/run_golden_evaluation.py`, and
`.env.example`. Deleted: none.

## 3. Golden Case Counts

Reviewed: 0. Draft: 1. Stale: 0. Rejected: 0. In review: 0.

`reviewed` requires a real human reviewer identity and timestamp, confirmed
source currentness, amendment reconciliation and zone crosswalk, complete
citations, present official fixtures, and matching SHA-256 checksums. Draft,
in-review, rejected, and stale cases never enter formal metrics.

## 4. Missing Official Fixtures

- `tests/fixtures/official_documents/jackson_hill_redevelopment_plan.pdf`
- `tests/fixtures/official_documents/jackson_avenue_redevelopment_plan.pdf`

The registration command computes only checksum, bytes, page count and
timestamp. It deliberately leaves human review pending and rejects paths
outside the fixture root.

## 5. Golden Evaluation and Gate

The current result is:

```text
Insufficient human-reviewed gold cases for production threshold evaluation.
```

The evaluator now exits non-zero unless formal reviewed-case thresholds pass.
For production with Buildable Concept requested, the internal gate blocks on a
missing/old report, insufficient cases, stale cases, checksum mismatch, any
critical false verification or cross-zone contamination, non-reproducible
calculations, or citation-integrity failure. A blocked request falls through to
the existing legacy Property Q&A route. Gate reports remain ContextVar-local
internal state and are not serialized into public responses.

## 6. UI E2E and Data Isolation

The existing Streamlit `AppTest` stack was reused. The production-validation
test loads the real `streamlit_app.py`, checks the top-level
`Additional Property Research Tools` section, and scans rendered elements for
forbidden internal field names. Existing property-page integration tests also
verify the section occurs once at main-page indentation. This is an in-process
Streamlit DOM test, not a separately executed Playwright browser run.

Forbidden public/UI names include retrieval URLs, shadow diffs, internal/raw
scores, retrieval trace, gate report and processing fingerprint.

## 7. Model Repeatability, Fallback and Repair

Canonical comparison normalizes numeric strings, feet/story units, whitespace,
condition/exception/assumption order, and citation ordering. Changes to
substantive values or classifications fail. Numeric claims must be a subset of
verified evidence values and reproducible calculation outputs; location
indices are treated as citation metadata.

Fallback output is passed through the same supplied validator and invalid
fallback output fails closed. No fallback free text is added to the public
schema. The bounded schema-repair environment setting is documented as one;
the existing structured-output call layer remains authoritative. Live model
stability was not run because `RUN_LIVE_MODEL_STABILITY_TESTS=1` and configured
model credentials were not provided.

Version material is hashed with document and evidence-bundle hashes. Example:

```json
{"processing_fingerprint": "sha256(document+evidence+sorted-version-metadata)"}
```

Fingerprint data remains internal. Prompt/schema/validator/calculation version
changes produce a different cache key without requiring OCR when the document
checksum is unchanged.

## 8. Remote PDF and OCR Security

Production-owned remote clients require HTTPS, an approved official domain,
no URL credentials, DNS resolution to globally routable addresses, redirect
count limits, and revalidation of the final URL. Content type, `%PDF` magic,
streaming bytes, page count, encrypted/corrupt/empty PDFs and configurable
resource limits fail closed. OCR policy rejects excessive pages and page-image
pixels. Injected clients remain available for deterministic tests and existing
provider adapters.

## 9. Actual Tests and Results

Targeted production validation:

```text
26 passed in 3.93s
```

Final offline:

```text
python -m pytest -q --basetemp .pytest-production-validation-final -p no:cacheprovider
1088 passed, 28 skipped in 23.62s
```

Live network (approved external access):

```text
$env:RUN_LIVE_NETWORK_TESTS="1"
python -m pytest -q --basetemp .pytest-production-validation-live-escalated2 -p no:cacheprovider
1114 passed, 2 skipped in 181.68s
```

The two skips are exactly the missing official fixtures. An earlier sandboxed
live attempt failed because socket access was denied; a 120-second approved
attempt timed out, then the completed 300-second run above passed.

## 10. Remaining Human Review Blockers

Acquire the two official PDFs without fabricating or redistributing
unapproved copies; register them; verify adoption/currentness and amendments;
annotate exact pages/tables/excerpts; approve the zone crosswalk; have a named
human reviewer promote cases; run the formal evaluator; and repeat until at
least 20 eligible reviewed cases meet all critical thresholds.

## 11. Feature Activation and Rollback

Activation order: production OCR provider and limits; fixture registration;
human review; Golden evaluation report; Golden gate; Buildable Concept v1;
Practical Concept layer. Evidence shadow mode may run before the gate passes.

Rollback: disable `NUIC_ENABLE_PRACTICAL_CONCEPT_LAYER`, then
`NUIC_ENABLE_BUILDABLE_CONCEPT_V1`. Keep the Golden gate enabled in production.
The unified endpoint and public schema require no rollback or migration; the
legacy Property Q&A path remains available.
