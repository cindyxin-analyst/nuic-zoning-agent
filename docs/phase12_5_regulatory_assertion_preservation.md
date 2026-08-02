# Phase 12.5: Regulatory Assertion Preservation

## Purpose

Phase 12.5 fixes an evidence propagation boundary. It does not extract new law, parse narrative summaries, change confidence weights, or weaken Phase 11. Structured evidence that already contains a field binding, official document ID, and locator is now preserved through Phase 10.

```text
Phase 6 evidence chunk
        | document / chunk / page / text
        v
Phase 7 structured field target or cited finding
        |
        v
Phase 10 RegulatoryAssertion
        | field / raw value / document / locator / scope
        v
Phase 11 provenance and conflict validation
        |
        v
ValidatedRegulatoryAssertion
        |
        v
Phase 12 confidence component
```

## Shared schema

`RegulatoryAssertion` now lives in `src/schemas/regulatory_assertion.py` and remains publicly available from `src.validation`. It includes `source_chunk_id`, `section_title`, and `quoted_text` in addition to the existing field, value, document, page, scope, and status data.

## ZoningRules propagation

`build_regulatory_assertions()` reads only validated `ZoningRules.source_sections` and their `EvidenceTarget` objects. Scalar targets preserve their scalar value. List-valued targets are grouped into one assertion per field and source citation so multiple permitted uses are not misclassified as mutually exclusive source conflicts.

Story-limit tiers are handled only after deterministic calculation selects an applicable tier. The resulting `max_stories` assertion uses the matched source-section index; non-applicable tiers are not promoted.

Both `FeasibilityAnalysisResult` and `FeasibilityReportPayload` now serialize `regulatory_assertions`. The Phase 11 typed adapter consumes this field directly.

## Phase 7 cited-finding propagation

`build_assertions_from_structured_answer()` accepts only findings that are:

- `status=found`;
- mapped by an explicit topic-to-field table;
- backed by at least one structured value;
- backed by at least one exact citation.

The adapter does not use `summary`, `conclusion`, warnings, or ordinary narrative text. A `not_found` coverage finding produces no assertion.

## Real-case result

The Jackson Hill local Phase 7 artifact contains a found `permitted_uses` finding with 17 structured values and citation `jackson_hill_rdp:0009`, page 10. Phase 12.5 aggregates those values into one field-specific assertion. Phase 11 now reports:

```text
permitted_uses: complete
verified assertion source: jackson_hill_rdp:0009
```

Use receives its evidence component points, but the case remains Low because max stories, coverage, and the regulatory document date remain unresolved. R-1 and Journal Square remain genuine structured-data gaps; their narrative demo summaries are not converted into assertions.

## Safety hardening

The Phase 12.5 safety pass establishes four additional boundaries:

- Raw or candidate assertions remain on the internal `FeasibilityAnalysisResult` used by Phase 11, but are excluded from serialized `FeasibilityReportPayload` output. Only Phase 11-verified facts cross the validated report boundary.
- A story-tier assertion takes its value from the extracted `StoryLimitTier`, not from the calculated envelope. The calculation may only select a tier. Selection metadata records the lot area, exact tier index and boundaries, inclusivity, approval path, calculation status, and matched evidence indexes. Any inconsistency between the selection and extracted tier fails closed and produces no assertion.
- List-valued assertions are recursively canonicalized and compared without regard to item order. Conflict groups remain separated by field, regulatory scope, and standard kind; scope and kind labels are normalized for case and whitespace before grouping.
- `src.schemas.regulatory_assertion.RegulatoryAssertion` is the only model definition. Validation retains its public re-export for backward-compatible imports.

## Final freeze

The final freeze makes three semantics and type boundaries explicit:

- `ListSemantics` has `set`, `ordered`, and `unknown` modes. Permitted, conditional, and prohibited use lists are sets. Procedural steps, priority rules, and approval sequences are ordered. Unknown list fields fail canonicalization instead of silently assuming either behavior. SET values ignore item order; ORDERED values preserve it.
- `select_story_limit()` now runs before the development calculation. The agent tool input carries a typed `StoryLimitDetermination`, and `calculate_zoning_envelope()` only consumes that selection. A valid-area calculation without a prior selection is rejected. Assertion propagation consumes the independent selection rather than reading the calculation output.
- `attach_confidence_to_report_payload()` is the final confidence-annotated report boundary. It accepts only an actual `ValidatedReportPayload` and explicitly rejects raw dictionaries, `FeasibilityAnalysisResult`, and `FeasibilityReportPayload`. Candidate assertions remain solely on the internal analysis result; the Phase 10 report compatibility field is empty and excluded from serialization.

## Post-freeze verification

- Story-tier assertions record `selection_type`, tier index and ID, selection basis, site-fact dependencies/values/units, source indexes, and the extracted assertion-value origin. Phase 11 requires the parcel and lot area to be verified, requires traceable parcel-source provenance, compares the dependency value with the property record, and independently reruns `select_story_limit()` before accepting the assertion.
- Missing, mismatched, and invalid story determinations use the `StoryLimitDeterminationError` domain family instead of generic calculator `TypeError`/`ValueError` failures.
- The final confidence-annotated report recursively excludes `raw_score`, `internal_score`, `applied_caps`, and component point fields. Internal numeric scoring remains available only on the internal `ConfidenceResult`.

## Commands

```powershell
python -m pytest tests/test_regulatory_assertion_propagation.py -q
python -m pytest tests/test_phase12_real_case_audit.py -q
python -m scripts.audit_confidence_real_cases
python -m pytest -q --basetemp=.pytest_tmp
```
