# Phase 12: Rule-Based Confidence Scoring

## Purpose and limits

Phase 12 measures how completely the current analysis is supported by valid, traceable official parcel and regulatory evidence. It is deterministic, rule-based, reproducible, and audit-friendly.

Confidence is **not** the probability of Planning Board approval, permit issuance, legal correctness, investment success, or financial success. It is not an LLM's subjective certainty. The scorer uses no LLM probability, network request, random value, current time, or sentiment analysis.

```text
Phase 10 Analysis
        │
        ▼
Phase 11 Validation
        │
        ├── verified fields
        ├── unverified fields
        ├── conflicts
        ├── blocking issues
        └── validated payload
        │
        ▼
Phase 12 Rule-Based Confidence
        │
        ├── component scoring
        ├── raw score
        ├── hard caps
        └── confidence level
        │
        ▼
User-facing output
        │
        └── High / Medium / Low only
```

## Weights and levels

| Component | Weight | Passing rule |
| --- | ---: | --- |
| Parcel match | 20 | Verified parcel identity plus address or coordinate linkage |
| Zoning match | 20 | Phase 11 verified the applicable zoning framework |
| Primary official document | 20 | Official primary document and explicit regulatory date verified |
| Height rule supported | 10 | Controlling story/height rule is in verified Phase 11 facts |
| Coverage rule supported | 10 | Controlling coverage rule is in verified Phase 11 facts |
| Use rule supported | 10 | Explicit official field-specific use assertion preserved |
| Parking rule supported | 5 | Explicit official requirement or exemption preserved |
| No unresolved conflicts | 5 | No conflict and adequate critical per-source assertion coverage |

The fixed total is 100. Missing or unchecked components receive zero; weights are never renormalized. An official, evidenced parking exemption receives the parking points because the exemption is itself a verified rule.

Internal audit levels are `90–100 = High`, `70–89 = Medium`, and `0–69 = Low`. Internal models retain an integer `raw_score` and post-cap `internal_score` for tests and auditing. `UserFacingConfidence` contains neither score nor percentage and displays only High, Medium, or Low. This avoids false precision.

The user-facing view also displays the scoring scope through one centralized mapping:

```text
Confidence: High
Scope: Development envelope
```

or:

```text
Confidence: Medium
Scope: Full zoning feasibility
```

## Component evidence rules

The scorer receives only `ValidationResult`, `ValidatedReportPayload`, and optional preserved `RegulatoryAssertion` objects. It does not receive or inspect raw Phase 10 zoning rules or calculations. A raw value therefore cannot earn points after Phase 11 marks its field unverified or excludes it from `verified_facts`.

Use and parking do not follow automatically from a zoning district name. They earn points only through an official, active, field-specific structured assertion. The no-conflict component also requires assertions for both critical v1 controls (`max_stories` and `max_lot_coverage_pct`); an empty assertion list is unknown coverage, not proof of no conflict.

## Assertion provenance boundary

Phase 12 now consumes `ValidationResult.verified_assertions` by default. Phase 11 canonicalizes each candidate, verifies its known official and non-superseded document, requires a locator, normalizes its value, checks scope and conflicts, and then emits a minimal `ValidatedRegulatoryAssertion`. Self-declared `is_official=True` or `status="active"` is never sufficient.

Each verified assertion receives a deterministic SHA-256 content ID over canonical field, canonical value, document ID, section ID, page, scope, and standard kind. JSON keys are sorted and compactly encoded in UTF-8. The ID provides stable association for auditing; it is not cryptographic identity authentication.

The legacy `regulatory_assertions=` parameter remains temporarily supported. When present, it restricts scoring to the subset whose recomputed IDs exactly match Phase 11's `verified_assertion_ids`. A changed value, document, section, page, scope, or kind is ignored and recorded as `unverified_external_assertions_ignored`. It can reduce eligible evidence but can never add evidence.

The legacy parameter is deprecated. Explicit use emits `DeprecationWarning`; normal production code must omit it and rely on `validation_result.verified_assertions`. It will be removed in a future major version.

## No-conflict field coverage

The no-conflict component checks all regulatory fields participating in the selected score: required height controls, coverage, and any participating use or parking fields. Full-feasibility scoring always requires use coverage. Project-critical parking can be enabled in `ConfidenceScoringConfig`. Every required field must have `assertion_coverage_by_field[field] == "complete"` and a confidence-eligible verified assertion. Empty or incomplete coverage is “conflict status unknown,” not “no conflict.”

## Controlling height requirements

Height scoring supports stories-only, feet-only, and combined controls. Requirements come from `ValidationResult.controlling_rule_fields["height"]` or an explicit `ConfidenceScoringConfig.required_height_fields`. Every required field must be present in verified fields and facts, have complete assertion coverage and a verified assertion, and be free of missing/conflict status. Unknown requirements fail closed; there is no partial score.

## Confidence profiles

`DEVELOPMENT_ENVELOPE` remains the default compatibility profile. Missing use or parking loses its component points but does not add a separate profile cap.

`FULL_ZONING_FEASIBILITY` treats the applicable use as necessary for High confidence. A missing or incompletely verified use caps the final score at 89 (Medium); an unresolved use conflict forces Low. Parking still loses five points without an extra cap unless `parking_is_critical=True`.

```text
Raw Phase 10 assertions
        │
        ▼
Phase 11 provenance, value, scope, locator and conflict checks
        │
        ├── verified_assertions
        ├── verified_assertion_ids
        └── assertion_coverage_by_field
        │
        ▼
Phase 12 profile-aware component scoring
```

## Hard caps

The raw component breakdown is preserved, but the final internal score is capped at 69 and the level is Low when any of these safety conditions applies:

- Phase 11 blocks factual report generation;
- the payload is `validation_only`;
- parcel or zoning is not identified;
- the primary official document is missing;
- a critical source conflict remains;
- blocking height, coverage, or assertion-coverage evidence is missing.

Warnings alone do not automatically trigger a cap. Optional missing information is represented by the affected component receiving zero.

## Deterministic explanations

Strengths and limitations use fixed templates keyed by component status. They never claim the analysis is definitely correct or predict an approval outcome. Each internal component records its weight, awarded points, supporting fields, related validation codes, and explanation.

## Public integration

```python
from src.confidence import (
    attach_confidence_to_report_payload,
    score_analysis_confidence,
)

confidence = score_analysis_confidence(
    validation_result,
    validated_payload,
    confidence_profile=ConfidenceProfile.FULL_ZONING_FEASIBILITY,
)
annotated = attach_confidence_to_report_payload(validated_payload, confidence)

# Safe for a user interface:
print(annotated.confidence.display_label)
```

Future report generation should consume `annotated.confidence`, not `ConfidenceResult.internal_score`. A validation-only payload can only be attached to Low confidence.

## Configuration and extension

Weights are centralized in `src/confidence/config.py`. A custom configuration must define all eight components with non-negative integer weights totaling exactly 100; invalid configuration fails immediately and is never normalized. To add a component, add its stable enum code, centralized weight, pure scorer, deterministic text templates, and boundary/failure tests.

## Commands

```powershell
python -m pytest tests/test_confidence_models.py -q
python -m pytest tests/test_confidence_components.py -q
python -m pytest tests/test_confidence_scoring.py -q
python -m pytest tests/test_confidence_report_adapter.py -q
python -m pytest tests/test_phase12_confidence_integration.py -q
python -m scripts.check_confidence_scoring
python -m compileall -q src scripts tests app.py streamlit_app.py
python -m pytest -q --basetemp=.pytest_tmp
```
