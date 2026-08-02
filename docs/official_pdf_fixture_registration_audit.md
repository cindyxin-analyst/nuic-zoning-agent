# Official PDF Fixture Registration Audit

## Status

Official PDF fixtures registered: **partially**.

- Jackson Hill is registered against the existing production registry.
- Jackson Avenue is present and structurally valid, but cannot be registered:
  no Jackson Avenue document record exists in `data/zoning_registry.json`.

Human-reviewed Golden Cases are still pending.
Production accuracy validation is not yet complete.

## Registry and Paths

| Document | Verified registry ID | Relative fixture path | Status |
|---|---|---|---|
| Jackson Hill Redevelopment Plan | `jackson_hill_rdp` | `tests/fixtures/official_documents/Jackson Hill Redevelopment Plan Amd 2 20240612.pdf` | registered, pending review |
| Jackson Avenue Redevelopment Plan | none | `tests/fixtures/official_documents/jackson_avenue_redevelopment_plan.pdf` | unregistered; registry review required |

The old manifest value `jackson_avenue_rdp` is not represented in the
production registry and was not accepted as authoritative.

Manifest: `tests/fixtures/official_documents/manifest.json`.
Golden Case template: `tests/golden_cases/templates.json`.

## Verified File Metadata

Jackson Hill:

- SHA-256:
  `5e7c1d0fdf142f72493aa0aee34efc6b34df36ce3df478189730671565e61d99`
- bytes: `9,611,710`
- pages: `33`
- magic: `%PDF-`
- text layer: good

Jackson Avenue:

- SHA-256:
  `0dabef477c7dbb99bf925a1c3182c60c1b62800867878d4609cb5d623f31f265`
- bytes: `5,175,197`
- pages: `14`
- magic: `%PDF-`
- text layer: image-only

The Jackson Avenue checksum is an audit observation only and has not been
written as a registered manifest checksum.

## Registration Behavior

The existing registration script was extended, not replaced. It now:

- resolves and constrains the file to the fixture root;
- requires `.pdf`, `%PDF-`, a readable unencrypted PDF and at least one page;
- requires the document ID to exist in the production registry;
- checks identifying PDF text against the registered document title;
- writes only project-relative paths;
- preserves prior checksums in registration history on replacement;
- marks replacements review-required;
- is idempotent when the checksum is unchanged;
- never changes human review, adoption, currentness, amendments or crosswalk.

Actual Jackson Hill registration was executed twice. Both calls returned the
same checksum and registration timestamp. The Jackson Avenue command failed
closed with:

```text
Document ID is not present in the production registry: jackson_avenue_rdp
```

## Tests

Fixture-specific command:

```text
python -m pytest tests/test_official_fixture_registration.py
tests/test_official_fixture_loader.py tests/test_fixture_path_security.py
tests/test_official_pdf_gold_fixtures.py -q -s

9 passed, 2 skipped
```

The remaining skips no longer say the files are missing. They explicitly say
human gold annotation is pending. Both real PDFs execute basic readability and
text-layer classification tests.

Golden counts remain `0 reviewed / 1 draft`. Adding a PDF is not human review,
and the production Golden Gate remains blocked.

Full offline regression:

```text
1095 passed, 28 skipped in 25.70s
```

Live official-network regression:

```text
1121 passed, 2 skipped in 142.73s
```

The two live skips are the pending human annotation gates above. Existing
base-zoning/Municode, remote-RDP, unresolved-document, Supporting Sources and
public-schema regressions passed. No public endpoint or serialization schema
was changed.

## Required Human/Registry Actions

1. A registry owner must determine whether Jackson Avenue is a standalone
   controlling document and approve its canonical document ID, title,
   official URL, adoption status and relationship to other plans.
2. A reviewer must confirm both documents' currentness and amendment
   reconciliation.
3. A reviewer must annotate zone crosswalk, exact citations, printed/PDF
   pages, tables, rows, columns, conditions and excerpts.
4. Only after those reviews may Golden Cases be promoted from draft.
