# Phase 15 - Unified Document Q&A

Status: Phase 15 complete after Phase 15.1 quality hardening.

Phase 15 unifies property-level zoning questions behind one user entry point:
`Ask About This Property`.

The user no longer chooses Base Zoning, Redevelopment Plan, Overlay, Historic, or
a document ID. The backend uses the resolved property/zoning context and the
existing applicable-document resolver to decide which official documents and
sections are eligible for retrieval.

## Backend flow

`src/property_qa.py` exposes:

- `answer_property_question(...)`
- `property_question_endpoint(payload)`

The local endpoint adapter is the repository equivalent of
`POST /api/property/question`. The project currently has no FastAPI or Flask app;
the boss-facing UI is Streamlit, and it calls the unified service directly.

Flow:

1. Validate the natural-language question.
2. Reuse an already resolved Streamlit property context. Deterministic fixtures
   are available only when `resolution_mode = "test_fixture"` is explicitly
   selected by tests or audit scripts.
3. Call `resolve_applicable_documents`.
4. Decompose the question into deterministic topics.
5. Build scoped retrieval plans.
6. Retrieve only from applicable, text-retrievable documents.
7. Exclude the official zoning map from regulatory text evidence.
8. Compose source-backed answer claims.
9. Assign citations from deduplicated supporting sources.
10. Compose a structured response with answer, answer claims, sources, notes,
    document status separation, topic results, and audit metadata.

## Retrieval safety

Base-zoning questions reuse the Phase 14 base-zoning pipeline.

Redevelopment-plan questions use the primary applicable RDP document and
subdistrict/zone scope where available. Supplemental LDO documents are not
searched for RDP answers unless separately scoped by the current context.

Supporting evidence must satisfy:

- `document_id` is in `applicable_document_ids`
- section filtering is applied when a real section-id scope is available
- official maps are never used as regulatory text evidence

## Response shape

The unified response includes:

- `answer`
- `answer_status`
- `answer_claims`
- `supporting_sources`
- `important_notes`
- `topic_results`
- `applicable_documents`
- `evidence_document_ids`
- `excluded_documents`
- `audit_metadata`

Local file paths are excluded from user-facing serialization.

`applicable_documents` contains every document selected by the resolver.
`evidence_document_ids` contains only documents actually used as cited evidence.
`excluded_documents` explains why registered or applicable documents were not
used as controlling evidence, such as an unverified amendment relationship,
text-retrieval unavailability, or official-map status.

For Jackson Hill, `jackson_hill_p2023_0090` remains applicable as a registered
potential amendment but is excluded from controlling evidence while its legal
relationship is unverified.

## UI

`streamlit_app.py` now renders one panel:

`Ask About This Property`

The panel provides shared example questions for every zoning context and renders:

- Answer
- Supporting Sources
- Important Notes
- developer audit details with applicable/evidence/excluded document IDs and
  topic statuses

Changing the analyzed address clears the previous property answer.

The repository currently uses Streamlit and does not expose an HTTP route.
`property_question_endpoint(payload)` is a repository-local, transport-neutral
adapter. If a FastAPI route is later added, it should reuse the same
request/response schemas.

## Partial answers

Phase 14.1 fail-closed states remain visible:

- `blocked_missing_section`
- `requires_project_details`
- unresolved currency diagnostics with `valid_as_of = null`

These states produce `partially_answered` rather than empty answers or fabricated
permissions.

## Historic scope audit

Historic sections are not blindly added to every question:

- `§345-58` is the H base district rule.
- `§345-59.6` is the Historic Districts Overlay provision.
- `§345-71` contains historic design standards.

For an H base-zone property with a named historic district, the historic answer
can cite all three roles when scoped evidence is retrieved. Design, demolition,
alteration, or construction conclusions still require project-specific details
and municipal review.
# Phase 15.2: in-memory official-document fallback

The unified `answer_property_question` service now treats a verified local index and a
registered official source as two acquisition paths for the same applicable document.
`auto` uses a matching local index first and otherwise fetches the registry URL into
memory; `local_index` and `remote_memory` are explicit audit/test controls.

Remote PDF and HTML responses are bounded, content-type checked, parsed, chunked, and
ranked without writing a document, extracted JSON, chunks, or an index. Initial URLs
must exactly match the zoning registry, HTTPS is mandatory, resolved private addresses
are rejected, and redirects must remain on a registered official host. PDF citations
use the actual file page (`page_index + 1`); HTML citations retain headings and anchors.

Each response records acquisition as `local_index`, `remote_memory_pdf`,
`remote_memory_html`, or `unavailable`. Remote failures fail closed as unresolved or
insufficient evidence and never instruct the user to open and search a document.

## Phase 15.3 preview and extractive claims

For resolved redevelopment-plan contexts, Streamlit loads the controlling registered
document through the same unified service layer and displays a bounded, page-selectable
preview with in-document search. Address changes clear the session-bound preview,
answer, and excerpts. The normal supporting-source cards contain the cited excerpt and
page locator rather than depending on an external-source button.

RDP passages produce `deterministic_extractive` claims without an API key. The unified
response includes typed `relevant_excerpts`; every excerpt is bounded and tied to the
cited chunk and real PDF page. Parsed documents are held in a process-only LRU-style
cache limited by a 15-minute TTL, eight documents, and 200 MiB total source bytes.

## Phase 15.4 structured RDP development rules

RDP questions now use a controlled taxonomy that keeps height, stories, each yard,
building coverage, lot coverage, FAR, density, lot dimensions, uses, parking,
accessory rules, and procedures distinct. Broad development questions generate
independent requests for these topics; historic and overlay requests are added only
when the resolved property context indicates them.

The deterministic RDP extractor reads scoped page text and recovered table rows into
typed `RdpDevelopmentRule` records with original value, optional normalized number,
units, minimum/maximum semantics, conditions, zone, page, source indexes, extraction
method, and validation status. Conditional graduated-height and transit-bonus rows
remain separate rather than being collapsed into an unconditional maximum. “Not
regulated by FAR or units per acre” is preserved as two distinct legal concepts.

The live PDF parser also attempts PyMuPDF `find_tables()` in memory. Extracted matrices
are retained on page objects; unsupported or failed extraction is marked explicitly and
the deterministic text-table parser remains available. Neither path writes CSV, JSON,
PDF, chunks, or an index.
