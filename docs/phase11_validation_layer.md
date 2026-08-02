# Phase 11: Deterministic Validation Layer

## Purpose

Phase 11 is the safety boundary between the Phase 10 analysis result and future factual report generation. It verifies that parcel, zoning, document, evidence, and calculation conclusions are traceable and reproducible. It does not call an LLM, access the network, infer missing rules, modify the source analysis, or choose between unresolved regulatory sources.

```text
Phase 10 Analysis Result
        |
        v
ValidationContext
        |
        v
Validation Rules
        |
        |-- Parcel validation
        |-- Zoning validation
        |-- Document validation
        |-- Evidence validation
        |-- Calculation validation
        `-- Conflict detection
        |
        v
ValidationResult
        |
        |-- Passed
        |      v
        |   ValidatedReportPayload
        |
        `-- Failed
               v
          Block factual report
          Generate validation findings only
```

## Existing models reused

The adapter consumes the existing `PropertyRecord`, `ZoningRecord`, `ZoningRules`, `RegulatoryDocumentReference`, `GetRegulatoryDocumentsToolOutput`, `ZoningCalculationResult`, `UnitCapacityCalculationResult`, and `FeasibilityAnalysisResult`. `ValidationContext` is nullable and also accepts legacy mappings so validation can inspect incomplete or pre-schema payloads rather than failing during input parsing.

Document references from Phase 10 are deterministically enriched from `data/zoning_registry.json`. No remote metadata is consulted. The adapter reads explicit regulatory dates, `version_label`, `status`, `legal_status`, and supersession fields when present. Status and version labels are descriptive only: they never substitute for an explicit adoption, effective, version, or current-as-of date.

## Checks and severity

The unified validator runs ten checks in a stable order:

1. parcel found;
2. positive lot area and parcel source;
3. zoning framework identified;
4. complete official primary document identified;
5. effective/adoption/current-version status known;
6. maximum stories supported by official evidence;
7. maximum lot coverage supported by official evidence;
8. deterministic calculation reproducibility;
9. unresolved source conflicts; and
10. configurable critical-rule completeness.

Warnings are non-blocking and produce `passed_with_warnings`. Error and critical issues block factual report generation. Critical issues always block. Issue identity is machine-readable through `ValidationCode`; aggregation deduplicates repeated code/field/source combinations.

## Evidence requirements

`collect_evidence_references` recognizes existing `source_sections`, `citations`, `evidence`, `rule_sources`, and `document_refs` shapes. A rule is verified only when:

- a non-empty source document identifier is present;
- that identifier belongs to an official document in the current context;
- the reference explicitly targets the rule field; and
- a page, section, chunk, source-section identifier, supporting text, or quoted text locates the evidence.

A numeric value without these properties is unverified even if it looks plausible. In particular, `max_stories=5` with `source_sections=[]` produces `MAX_STORIES_EVIDENCE_MISSING`, blocks factual reporting, and excludes `5` from the validated report payload.

Target names are canonicalized through a small explicit alias map (for example, `maximum_stories` maps to `max_stories`). Unrelated evidence cannot verify a field. Invalid bindings distinguish missing/mismatched targets, unknown/unofficial/superseded documents, and missing locators with stable codes.

## Source conflicts and precedence

`RegulatoryAssertion` represents field-specific claims for conflict checking. Values are normalized with field semantics before comparison:

- percentages normalize `70`, `70%`, and `0.70` to 70%;
- height and setbacks normalize supported feet representations;
- stories require a positive integer and never truncate `5.5`;
- area values normalize to square-foot numeric values when already expressed in the supported schema.

Assertions are grouped by field, regulatory scope, and minimum/maximum kind. Different explicit scopes are not conflicts. Precedence is applied only when a document is explicitly marked inactive/superseded or an active assertion explicitly lists the old document in `supersedes`. Dates alone never resolve a conflict.

Phase 10 may provide `regulatory_assertions`, `per_source_assertions`, or `source_assertions`. The adapter preserves each assertion's raw value, canonical value, source document, section/page, status, scope, and standard kind. Critical final values without a preserved per-source assertion fail closed with `SOURCE_ASSERTIONS_INCOMPLETE`.

For downstream confidence scoring, Phase 11 emits only confidence-eligible `verified_assertions`, their deterministic `verified_assertion_ids`, and `assertion_coverage_by_field`. Eligibility requires a canonicalizable value, matching known official non-superseded document, valid locator, compatible scope, and no blocking field issue or unresolved conflict. External callers cannot make an assertion eligible merely by declaring it official or active.

## Derived-field dependency safety

Derived values are verified recursively against an explicit graph: lot area and coverage feed footprint; footprint and stories feed gross envelope; gross envelope, efficiency, and average unit size feed raw unit capacity; raw capacity feeds the rounded planning estimate. An unverified or conflicting dependency invalidates every downstream value. Cycles fail closed with `DERIVED_FIELD_DEPENDENCY_CYCLE`.

## Calculation reproducibility

The validator reads the existing envelope fields and formula metadata, then recomputes:

```text
footprint = lot_area_sq_ft * max_lot_coverage_pct / 100
gross envelope = footprint * applied_max_stories
```

Comparisons use `rel_tol=1e-6` and `abs_tol=0.01`. Missing inputs, missing formula metadata, missing output, normalization failure, and output mismatch have distinct stable validation codes.

## Report guard

Future Phase 12 report generation must consume `ValidatedReportPayload`, not raw `ZoningRules` or `FeasibilityReportPayload`:

```python
from src.validation import (
    build_validated_report_payload,
    ensure_report_generation_allowed,
    validate_zoning_analysis,
)

validation = validate_zoning_analysis(phase10_result)
safe_payload = build_validated_report_payload(phase10_result, validation)

# Use this before generating a factual development report.
ensure_report_generation_allowed(validation)
```

`build_validated_report_payload` remains safe even on failure: it includes only verified, non-conflicting facts plus sanitized validation findings and explicit fallback messages. Failed output has `report_mode="validation_only"`; raw calculations and raw unit estimates are never copied wholesale. A due-diligence/validation-failure report may use that payload, but a factual development report must call the guard and will receive `ReportGenerationBlockedError` when validation failed.

## Adding a rule

1. Add a stable `ValidationCode` when existing codes do not express the failure.
2. Implement a pure function returning `ValidationCheck` in `src/validation/rules.py`.
3. Do not mutate the context or invoke external services.
4. Add the check to the ordered list in `validate_zoning_analysis`.
5. Update verified/unverified field aggregation and the report guard when the rule protects a reportable fact.
6. Add happy-path, missing, invalid, conflict, and serialization tests as applicable.

## Commands

```powershell
python -m pytest tests/test_validation_models.py -q
python -m pytest tests/test_validation_rules.py -q
python -m pytest tests/test_validation_conflicts.py -q
python -m pytest tests/test_validation_report_guard.py -q
python -m pytest tests/test_phase11_validation_integration.py -q
python -m pytest tests/test_validation_dependencies.py tests/test_validation_evidence_binding.py -q
python -m scripts.check_validation_layer
python -m pytest -q --basetemp=.pytest_tmp_phase11
```
