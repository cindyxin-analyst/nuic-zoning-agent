# Evidence Retrieval and Preliminary Concept Audit

## Existing system reused

The implementation audit found these production boundaries and retained them:

- Registry and applicability: `data/zoning_registry.json`,
  `src/document_resolver.py`, `src/regulatory_routing.py`.
- Native/local PDF acquisition: `src/pdf_ingestion.py`.
- Remote in-memory PDF acquisition: `src/remote_pdf_document_provider.py`.
- Layout/section chunking: `src/section_chunker.py`,
  `src/section_hierarchy.py`.
- HTML/Municode: `src/html_ingestion.py`, `src/municode_ldo_provider.py`,
  and the versioned `storage/chunks/jersey_city_ldo.jsonl` derivative.
- Topic planning/retrieval: `src/agent/question_decomposition.py`,
  `src/base_zoning_pipeline.py`, `src/zone_regulation_pipeline.py`,
  `src/zoning_retrieval.py`, `src/in_memory_document_retrieval.py`.
- Structured extraction: `src/agent/structured_zoning_pipeline.py`,
  `src/rdp_rule_extractor.py`, `src/llm/openai_structured_output.py`.
- Validation and safety isolation: `src/validation/`,
  `src/evidence_guardrails.py`, `src/agent/regulatory_assertions.py`.
- Deterministic calculations: `src/calculations/`,
  `src/geometry_envelope.py`, `src/services/development_scenario_service.py`.
- Unified answer/composition: `src/unified_property_question.py`,
  `src/property_question_api.py`, `src/property_qa.py`,
  `src/base_zoning_narrative.py`.
- Public consumers: FastAPI property-question and development-analysis
  endpoints, `streamlit_app.py`, agent orchestration, and report/confidence
  adapters.

No second registry, applicability resolver, public property-question endpoint,
confidence scorer, or zoning calculation engine was added.

## Current call chain

`question -> classify/decompose intent -> resolve applicable documents ->
topic-scoped retrieval -> structured extraction -> Phase 11/topic validation ->
Phase 8/9/16 deterministic calculations -> unified answer/source composition`

Ordinary Q&A and buildability questions enter the same unified service but have
different topic plans. Existing retrieval was already more than a single
`vector_search(question, top_k=5)`: it includes document/section/zone scoping
and topic retrieval. The new retrieval orchestrator makes staged and second-pass
behavior explicit without replacing those providers.

## Audit answers

1. Files are not all flattened uniformly. Existing in-memory PDF and Municode
   models preserve pages/sections; the legacy local ingestion also persists
   structured page/table artifacts.
2. Some leaf functions accept `top_k`, but the production chain is not only a
   single top-k vector call. Topic and exact-scope retrieval already exist.
3. Legacy chunks can separate surrounding prose, while tables are represented
   separately in PDF/index artifacts. The v1 ingestion schema makes tables
   atomic retrieval records.
4. The remote provider had a coarse document-wide text-layer test. The new
   detector uses effective characters, block count, blank-page ratio, image
   coverage and invalid-character rate.
5. Municode production retrieval uses a versioned section-aware derivative,
   not root-page visible text. A live dynamic refresh remains an operational
   provider concern.
6. Citation loss risk is between candidate retrieval and free-form composition.
   Existing structured pipelines already bind sources; v1 findings require
   citations before a substantive claim is accepted.
7. Both ordinary and buildability questions use the unified endpoint, with
   different decomposed topic bundles.
8. Existing topic retrieval has fallbacks, but no uniform coverage matrix.
   The v1 orchestrator records every slot and exhausts targeted second-pass
   heading/phrase/table/context/cross-reference/OCR/provider attempts.
9. Some optional LLM narrative paths exist, but validated public payloads are
   constructed from structured findings/assertions and guarded sources. The new
   concept builder consumes only verified findings and calculation outputs.
10. No conversational auto-update path was found. Registry/content refreshes
    are explicit ingestion operations. The new append-only correction store
    excludes unapproved or untested corrections from production reads.

## Compatibility and feature flags

`SourceDocument` and `RuleFinding` are versioned internal schemas. URLs marked
as internal retrieval metadata are excluded from normal serialization.
PropertyRecord, ZoningRecord, ZoningRules, ValidationResult,
verified_assertions, ConfidenceAnnotatedReportPayload, existing report
payloads, the property-question endpoint and Streamlit consumers are unchanged.

New buildable-concept behavior is disabled unless
`NUIC_ENABLE_BUILDABLE_CONCEPT_V1=1` (or explicitly enabled by an internal
caller under test). OCR is provider-injected and is invoked only for partial or
image-only text layers. Hybrid/re-retrieval is opt-in by calling the adapter;
the existing endpoint behavior is unchanged during the first pass.

## Remaining operational work

- The repository does not contain a committed
  `jackson_avenue_redevelopment_plan.pdf` scanned fixture, so the generic
  image-only/OCR tests use a generated image-only PDF. Official fixture
  acquisition and gold annotation remain required.
- OCR preprocessing/orientation/deskew/denoise and a production OCR engine are
  deployment dependencies; critical numeric tokens fail closed below 0.92.
- `pdfplumber`, Playwright and a multimodal table provider are not current
  dependencies. Their strategy boundaries are optional deployment work rather
  than silently adding network/browser dependencies.
- Official document adoption/currentness, amendment reconciliation, zone
  crosswalk, OCR/map interpretation, surveys, professional design review and
  municipal determinations remain human gates.
