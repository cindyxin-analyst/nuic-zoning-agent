# Source Management Guide

Source Manager lets an authorized NUIC manager maintain official zoning ordinances, redevelopment plans, overlays, amendments, maps, design standards, historic regulations, resolutions, and official municipal webpages without editing code.

New material is never available to property answers immediately. The safe sequence is Draft → Processing → Human Review → Testing → Activation.

## Add a PDF

Open **Source Manager → Add New Source**, choose **Upload PDF**, select the official file, and complete the document metadata. Native-text and scanned PDFs use the existing NUIC extraction pipeline; scanned files are marked for OCR automatically. Select **Create Draft Source**.

## Add a website

Choose **Add Website URL** and provide an official public URL. Local, private-network, credential-bearing, and non-approved hosts are rejected. NUIC keeps the content hash and an auditable snapshot. A failed or empty fetch creates no source.

## Complete metadata

- **Document Name:** official public title.
- **Authority:** body that issued or adopted the document.
- **Effective Date:** legal effective date, not upload date. Select “not yet verified” when unknown; activation remains blocked.
- **Applicable Zone / Overlay / RDP:** choose existing canonical names. IDs cannot be typed manually.
- **Relationship:** New, Amendment, or Replacement. Amendments and replacements require the related existing document.

## Review extracted rules

Review every candidate against its page, section, and excerpt. Confirm correct candidates, correct values with a note, or exclude them with a reason. Confidence is only a review aid. A number without provenance cannot be confirmed.

## Validate, test, and activate

Use **Validate Source**, **Build Test Index**, **Run Source Tests**, and **Test This Source With an Address**. Confirm the selected source, page citations, exclusions, conflicts, and differences from production. Passed source tests and reviewed Golden Cases are required before activation.

Activation stages a candidate index and changes production atomically. Failure leaves the previous production index unchanged.

## Replace, amend, deactivate, or restore

- **Replace:** add a new draft and select the active source it replaces. The old source remains active until successful activation.
- **Amend:** identify the base document, effective date, amended sections, effect, and cited amended text.
- **Deactivate:** select a reason. The source is retained but leaves retrieval.
- **Restore:** use Version History, review affected areas, and confirm twice. A failed rollback does not change production.

## Results and failures

**Passed** meets the checked requirement. **Warning** requires review but is not necessarily blocking. **Failed** blocks activation. When processing fails, open the error reference, correct the file or metadata, and reprocess. Do not create a replacement simply to bypass a failure.
