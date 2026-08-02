---
name: nuic-fix-rule-extraction
description: >
  Diagnose and fix cases where an applicable regulatory document contains a
  zoning rule but NUIC returns Requires Review, Not Found, no supported claim,
  or an incorrect structured assertion. Use for extraction, normalization,
  citation, applicability, and validation failures. Do not use for unregistered sources.
---

# Fix rule extraction

Reproduce the case. Check document resolution, ingestion, page/section/table/map,
retrieval expansion, structured schema, normalization, applicability, validator
rejection, claim/source relationships, answer composition, and UI rendering.
Classify the earliest failure as source not resolved, ingestion failed,
retrieval missed, table parsing failed, map condition unresolved, normalization
failed, applicability unresolved, validation rejected, composition dropped
claim, or UI omitted field. Fix that earliest layer; never hardcode the answer
in UI/composition. Add a minimal fixture, run relevant Phase tests and the
complete suite, report the cause and fix, then stop.
